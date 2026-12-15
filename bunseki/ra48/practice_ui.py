from .practice import ACTIONS, dashboard, open_lesson, practice, review
from .tutor import LESSONS, SKILLS, VERSION

def teacher_panel(st,call):
    row,stats,tickets=call(dashboard)
    st.subheader('Práctica guiada · 4-8')
    if tickets:
        st.warning('Revisiones docentes pendientes')
        for t in tickets:
            k=str(t['id'])
            st.write(f"Turno {k} · Sesión {t['lesson']} · {SKILLS[t['skill']]}")
            st.caption('Hipótesis para contrastar con el estudiante: '+t['hypothesis'])
            action=st.selectbox('Apoyo realizado · turno '+k,ACTIONS,index=None,key='class_action_'+k)
            if st.button('Registrar revisión '+k,disabled=action is None,key='review_'+k):
                call(review,t['id'],action)
                st.rerun()
    if stats:
        st.caption('Actividad académica del paralelo. Los conteos corresponden a respuestas, no a estudiantes.')
        st.dataframe([dict(r) for r in stats],hide_index=True)
    st.button('Actualizar actividad y turnos',key='ra48_refresh')
    if row and row['elapsed']<3000:
        st.info(f"Sesión {row['lesson']} en curso. Quedan {3000-row['elapsed']} segundos al actualizar.")
        return False
    if row and row['lesson']==2:
        return not tickets
    n=2 if row else 1
    title,pred,model,skills=LESSONS[n]
    st.write(f'Sesión {n} · {title}')
    st.write('0–10 min · '+pred)
    st.write('10–25 min · '+model)
    st.write('25–45 min · '+', '.join(SKILLS[k] for k in skills))
    st.write('45–50 min · Tarea de salida sin pistas.')
    from .tutor import item,challenge
    with st.expander('Revisar ejercicios antes de habilitarlos'):
        for skill in skills:
            for i in range(3):
                stem,opts,hints=item(skill,i)
                st.write(stem)
                for answer,error in opts:
                    st.text(answer+' · '+(error or 'Respuesta correcta'))
                for h in hints:st.text(h)
        for exit_task in (False,True):
            stem,options,key=challenge(n,exit_task)
            st.write(stem)
            for i,opt in enumerate(options):st.text(opt+(' · Correcta' if i==key else ''))
    approved=st.checkbox('Revisé los ejemplos y autorizo esta sesión de 50 minutos.',key=f'approve_{n}')
    if st.button('Abrir sesión '+str(n),disabled=not approved or bool(tickets),key=f'lesson_{n}'):
        call(open_lesson,n)
        st.rerun()
    return False

def learner_panel(st,call):
    d=call(practice)
    state=d['state']
    st.subheader('Práctica guiada')
    if 'lesson' in d:
        st.write(f"Sesión {d['lesson']} · {LESSONS[d['lesson']][0]}")
        st.caption(f"Tiempo restante al actualizar: {d['seconds']//60} min {d['seconds']%60} s.")
    if state=='task':
        if d['skill'] in SKILLS:
            st.write(SKILLS[d['skill']])
        else:
            st.info('Reto de transferencia sin pistas' if d['skill']=='reto' else 'Salida individual sin pistas')
        if d['hint']:
            st.write('Posible dificultad que conviene revisar: '+d['hypothesis']+'.')
            st.info('Pista · '+d['hint'])
        with st.form('practice_'+d['token']):
            value=st.radio(d['stem'],d['options'],index=None,key='choice_'+d['token'])
            send=st.form_submit_button('Comprobar y guardar')
        if send:
            if value is None:
                st.warning('Selecciona una respuesta antes de continuar.')
            else:
                reply=call(practice,d['token'],d['options'].index(value))
                st.session_state['practice_notice']=reply['correct']
                st.rerun()
    elif state=='teacher':
        st.warning(f"Tres intentos. Muestra al docente el turno {d['ticket']} y explica tu primer paso. Después de la revisión, actualiza la sesión.")
    elif state=='class':st.write(d['text'])
    elif state=='pause':st.success('Práctica registrada. Explica tu razonamiento al docente y actualiza en el minuto 45 para la salida.')
    elif state=='done':st.success('Salida registrada. La sesión ha terminado para ti.')
    else:st.info('No hay una sesión abierta. Espera la indicación del docente.')
    if 'practice_notice' in st.session_state:
        correct=st.session_state.pop('practice_notice')
        if correct:st.success('Respuesta guardada · Correcta')
        else:st.warning('Respuesta guardada · Revisa tu razonamiento')
    st.button('Actualizar sesión',key='practice_refresh')
