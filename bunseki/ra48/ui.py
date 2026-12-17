"""Authenticated Streamlit route. Only call after the normal session guard."""
import os
import re
import psycopg2
from .service import transaction, access, advance, attempt, decision, one, PHASES, require
from bunseki.assessment_attempts import AttemptError

def route(st,connect,user,hash_password,verify_password):
    if user.get('role') in ('teacher','docente'):
        if user.get('password_temporal') or user.get('primer_ingreso'):
            return
        from .preview import preview
        if preview(st,connect,user)=='draft':
            return
    render(st,connect,user,hash_password,verify_password)

def render(st,connect,user,hash_password,verify_password):
    uid=int(user['id'])
    teacher=user.get('role') in ('teacher','docente')
    def call(fn,*args,**kw):
        with transaction(connect) as cur:
            return fn(cur,uid,*args,**kw)
    try:
        with transaction(connect) as cur:
            s=access(cur,uid,teacher,preparation=not teacher)
            resume=False
            submitted=False
            if not teacher and s['phase'] in ('PRE','POST'):
                progress=one(cur,'''SELECT max(a.status::text) AS state FROM ra48.results r
                    JOIN assessment_attempts a ON a.id=r.attempt AND a.user_id=r.uid
                    WHERE r.uid=%s AND r.moment=%s''',
                    (uid,s['phase']))['state']
                resume=progress=='in_progress'
                submitted=progress=='submitted'
    except PermissionError:
        return
    except (psycopg2.Error,RuntimeError,ValueError):
        st.sidebar.warning('RA48 no está disponible.')
        return
    if not teacher and s['phase']=='CERRADO':
        st.sidebar.info('Cálculo I · 4-8 · Matrícula verificada. Pretest y postest cerrados.')
        if s['password_temporal'] or s['primer_ingreso']:
            st.sidebar.caption('Entra en Derivada por límites · 4-8 para actualizar tu contraseña.')
    direct=not teacher and s['phase']=='PRE'
    if direct:
        st.sidebar.info('Cálculo I · 4-8 · Pretest de derivada por límites')
        if submitted and st.sidebar.toggle('Volver al panel general',key=f'ra48_return_{uid}'):
            return
    elif resume:
        st.sidebar.info('Evaluación pendiente · Se recuperó tu intento.')
    elif not st.sidebar.toggle('Derivada por límites · 4-8',key=f'ra48_{uid}'):
        return
    if st.sidebar.button('Cerrar sesión',key='ra48_logout'):
        st.session_state.clear()
        st.rerun()
    st.title('Derivada por límites')
    phase=s['phase']
    if direct and not submitted:
        if resume:
            st.info('Recuperamos tu intento. Se mantiene la hora límite original.')
        else:
            st.info('Pretest del paralelo 4-8. El tiempo comienza cuando pulses Iniciar evaluación. No necesitas entrar a Evaluación general.')
    st.caption('Cálculo I · PMF-S-MA-4-8 · RA48-v1')
    try:
        if teacher:
            if st.sidebar.toggle('Seguimiento individual · 4-8',key='ra48_active_monitor'):
                from .monitor import load,show
                with transaction(connect) as cur:
                    data=load(cur,uid)
                show(st,data)
                st.stop()
            st.write('Fase actual',phase)
            from .service import consent_information
            ready=True
            if phase=='CERRADO' and not consent_information():
                ready=False
                st.warning('Apertura bloqueada. Falta el aviso de participación.')
            if phase=='CERRADO' and ready:
                st.info('Pasar a PRE habilita el pretest para el grupo. El postest permanecerá cerrado.')
            if phase=='INTERVENCION':
                from .practice_ui import teacher_panel
                ready=teacher_panel(st,call)
            if phase!='FIN' and ready:
                nxt=PHASES[PHASES.index(phase)+1]
                ok=st.checkbox('Confirmo el cierre de la fase actual y el paso a '+nxt,key='confirm_'+phase)
                if st.button('Pasar a '+nxt,disabled=not ok,key='next_'+phase):
                    call(advance,phase)
                    st.rerun()
                st.caption('El cambio queda registrado. Los intentos vigentes impiden el cierre.')
        elif s['password_temporal'] or s['primer_ingreso']:
            st.info('Protege tu cuenta para realizar la actividad académica. La participación en la investigación es voluntaria.')
            with st.form('ra48_password'):
                new=st.text_input('Nueva contraseña',type='password')
                repeat=st.text_input('Repetir contraseña',type='password')
                activate=st.form_submit_button('Actualizar contraseña')
            if activate:
                if new!=repeat or len(new)<8 or not all(re.search(p,new) for p in ('[a-zA-Z]','[0-9]','[^a-zA-Z0-9]')):
                    st.warning('Usa al menos 8 caracteres con letras, números y un símbolo. Repite la misma contraseña.')
                else:
                    with transaction(connect) as cur:
                        access(cur,uid,preparation=True)
                        old=one(cur,'SELECT password_hash FROM users WHERE id=%s AND (password_temporal OR primer_ingreso) FOR UPDATE',(uid,))
                        require(not verify_password(new,old['password_hash']))
                        cur.execute('UPDATE users SET password_hash=%s,password_temporal=false,primer_ingreso=false WHERE id=%s',
                                    (hash_password(new),uid))
                    st.session_state.clear()
                    st.rerun()
        else:
            from .service import consent_information
            info=consent_information()
            if phase=='CERRADO':
                from .service import audit
                from datetime import datetime
                from zoneinfo import ZoneInfo
                marker=f'ra48_ready_{uid}'
                today=datetime.now(ZoneInfo('America/Guayaquil')).date()
                if st.session_state.get(marker)!=today:
                    try:
                        with transaction(connect) as cur:
                            fresh=access(cur,uid,preparation=True)
                            require(fresh['phase']=='CERRADO' and not fresh['primer_ingreso'] and not fresh['password_temporal'])
                            audit(cur,uid,'module_ready',fresh['version'])
                        st.session_state[marker]=today
                    except psycopg2.Error:
                        st.warning('No se confirmó el registro de acceso. Pulsa Actualizar fase.')
                st.success('Acceso verificado. No se ha iniciado ningún intento. Cuando el docente avise, pulsa Actualizar fase.')
                st.button('Actualizar fase',key='ra48_refresh_phase')
                st.stop()
            from .service import current_consent
            accepted=call(current_consent)
            key=f'ra48_consent_{uid}'
            def record_choice():
                try:
                    call(decision,st.session_state[key],info)
                except (PermissionError,psycopg2.Error,RuntimeError,ValueError):
                    st.error('No se confirmó el cambio. Verifica el estado y vuelve a intentarlo.')
            st.write(info)
            st.session_state[key]=accepted
            st.checkbox('Autorizo el uso de mis datos para esta investigación',key=key,on_change=record_choice)
            st.caption('Autorización registrada' if accepted else 'Sin autorización para investigación')
            if phase=='POST':
                with transaction(connect) as cur:
                    eligible=one(cur,"SELECT EXISTS(SELECT FROM ra48.results WHERE uid=%s AND moment='PRE' AND scores IS NOT NULL) AS ok",(uid,))['ok']
                if not eligible:
                    st.info('Se requiere una entrega válida del pretest. Consulta al docente.')
                    st.stop()
            if phase in ('PRE','POST'):
                student_ui(st,call,uid,phase)
            elif phase=='INTERVENCION':
                from .practice_ui import learner_panel
                learner_panel(st,call)
            else:
                st.info({'CERRADO':'El pretest todavía está cerrado.','INTERVENCION':'Sesiones de práctica con el docente. El postest sigue cerrado.','FIN':'Evaluaciones cerradas.'}[phase])
    except (PermissionError,psycopg2.Error,AttemptError,ValueError):
        st.warning('La operación no se completó. Verifica la fase, tu acceso y la conexión con el docente.')
    st.stop()

def student_ui(st,call,uid,phase):
    st.subheader('Pretest' if phase=='PRE' else 'Postest')
    marker=f'ra48_seen_{uid}_{phase}'
    view=call(attempt,phase,'view' if st.session_state.get(marker) else 'resume')
    if view['state']=='open':
        st.session_state[marker]=True
    state=view['state']
    if state=='ready':
        st.write('20 preguntas · 50 minutos · un intento reanudable. Sin tutor. Puedes omitir preguntas.')
        if st.button('Iniciar evaluación',key=f'start_{uid}_{phase}'):
            call(attempt,phase,'start')
            st.session_state[marker]=True
            st.rerun()
        return
    if state=='submitted':
        st.success('Entrega registrada.')
        return
    if state not in ('open','timeout'):
        st.warning('Intento cerrado sin entrega válida. Consulta al docente.')
        return
    rev=view['revision']
    scope=f"ra48_{uid}_{phase}"
    if state=='open':
        from zoneinfo import ZoneInfo
        deadline=view['deadline'].astimezone(ZoneInfo('America/Guayaquil')).strftime('%H:%M:%S')
        if st.button('Informar un corte de conexión',key=marker+'_report'):
            call(attempt,phase,'report')
            st.info('Aviso registrado para el docente. Se mantiene el plazo original.')
        mins,secs=divmod(view['seconds'],60)
        st.caption(f'Hora límite en Ecuador: {deadline} · Al actualizar quedaban {mins}:{secs:02d}. El reloj sigue si sales.')
        pos=view['position']
        q=view['items'][pos]
        code=q['item_code']
        count=sum(v is not None for v in view['choices'].values())
        st.progress(count/20,text=f'{count} de 20 respondidas · Pregunta {pos+1} de 20')
        opts=q['options']+['Omitir']
        previous=view['choices'].get(code)
        key=f'{scope}_{code}_{rev}'
        def persist(action,target=None):
            try:
                if action=='save':
                    val=st.session_state[key]
                    result=call(attempt,phase,'save',code,None if val=='Omitir' else val,revision=rev)
                else:
                    result=call(attempt,phase,'move',position=target,revision=rev)
                if result['state']!='open':
                    st.session_state[scope+'_error']=True
            except (PermissionError,psycopg2.Error,AttemptError,ValueError,KeyError):
                st.session_state.pop(key,None)
                st.session_state[scope+'_error']=True
        if st.session_state.pop(scope+'_error',False):
            st.error('No se confirmó el último cambio. Se recuperó la versión del servidor. Revisa tu respuesta.')
        index=opts.index(previous) if previous else (4 if code in view['choices'] else None)
        st.radio(q['question'],opts,index=index,key=key,on_change=persist,args=('save',))
        if code in view['choices']:
            st.success('Guardado en el servidor · '+(previous or 'Omisión'))
        else:
            st.caption('Sin respuesta guardada. Antes de salir espera la confirmación del servidor.')
        left,right=st.columns(2)
        left.button('Anterior',disabled=pos==0,key=scope+'_prev',on_click=persist,args=('move',pos-1))
        right.button('Siguiente',disabled=pos==19,key=scope+'_next',on_click=persist,args=('move',pos+1))
        jump=scope+'_jump_'+str(rev)
        def jump_to():
            persist('move',st.session_state[jump]-1)
        st.selectbox('Ir a la pregunta',list(range(1,21)),index=pos,key=jump,on_change=jump_to)
        missing=[str(i+1) for i,x in enumerate(view['items']) if not view['choices'].get(x['item_code'])]
        st.caption('Sin responder: '+(', '.join(missing) or 'ninguna'))
    else:
        st.warning('Tiempo agotado. Solo podrás confirmar el envío de las respuestas guardadas antes del límite.')
    ok=st.checkbox('Confirmo la entrega de lo guardado. Las omisiones valen cero.',key=f'confirm_{uid}_{phase}_{state}_{rev}')
    if st.button('Entregar evaluación',disabled=not ok,key=f'submit_{uid}_{phase}_{state}_{rev}'):
        call(attempt,phase,'submit',confirm=True,revision=rev)
        st.rerun()
