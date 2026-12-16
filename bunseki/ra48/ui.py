"""Authenticated Streamlit route. Only call after the normal session guard."""
import os
import re
import psycopg2
from .service import transaction, access, advance, attempt, decision, one, PHASES, require
from bunseki.assessment_attempts import AttemptError

def render(st,connect,user,hash_password,verify_password):
    uid=int(user['id'])
    teacher=user.get('role') in ('teacher','docente')
    def call(fn,*args,**kw):
        with transaction(connect) as cur:
            return fn(cur,uid,*args,**kw)
    try:
        with transaction(connect) as cur:
            s=access(cur,uid,teacher)
            resume=False
            if not teacher and s['phase'] in ('PRE','POST'):
                resume=one(cur,'''SELECT EXISTS(SELECT FROM ra48.results r
                    JOIN assessment_attempts a ON a.id=r.attempt AND a.user_id=r.uid
                    WHERE r.uid=%s AND r.moment=%s AND a.status='in_progress') pending''',
                    (uid,s['phase']))['pending']
    except PermissionError:
        return
    except (psycopg2.Error,RuntimeError,ValueError):
        st.sidebar.warning('RA48 no está disponible.')
        return
    if resume:
        st.sidebar.info('Evaluación pendiente · Se recuperó tu intento.')
    elif not st.sidebar.toggle('Derivada por límites · 4-8',key=f'ra48_{uid}'):
        return
    if st.sidebar.button('Cerrar sesión',key='ra48_logout'):
        st.session_state.clear()
        st.rerun()
    st.title('Derivada por límites')
    phase=s['phase']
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
            ready=True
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
                        access(cur,uid)
                        old=one(cur,'SELECT password_hash FROM users WHERE id=%s AND (password_temporal OR primer_ingreso) FOR UPDATE',(uid,))
                        require(not verify_password(new,old['password_hash']))
                        cur.execute('UPDATE users SET password_hash=%s,password_temporal=false,primer_ingreso=false WHERE id=%s',
                                    (hash_password(new),uid))
                    st.session_state.clear()
                    st.rerun()
        else:
            info=os.environ.get('RA48_APPROVED_INFORMATION','').strip()
            with st.expander('Participación voluntaria en la investigación'):
                st.write('Tu decisión no afecta al acceso académico ni a la nota. Sin autorización se excluyen tus resultados del análisis.')
                if info:
                    st.text(info)
                    if st.button('Autorizo el uso de mis resultados para RA48'):
                        call(decision,True,info)
                        st.success('Autorización registrada.')
                if st.button('No participar o retirar autorización'):
                    call(decision,False,info or 'RA48-v1 · Exclusión')
                    st.success('Tus resultados quedan fuera del análisis.')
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
