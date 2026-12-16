"""Read-only operational view. Research decisions remain private."""
from .service import VERSION
from .preview import status

def load(cur,uid):
    info,pre,post=status(cur,uid,False)
    cur.execute("""SELECT ap.code,ap.start_date,ap.end_date,
      (SELECT count(*) FROM courses WHERE academic_period_id=s.period) AS shared
      FROM ra48.study s JOIN academic_periods ap ON ap.id=s.period WHERE s.version=%s""",(VERSION,))
    period=cur.fetchone()
    cur.execute("""SELECT m.uid,trim(concat_ws(' ',f.last_names,f.first_names)) AS student,
        CASE WHEN u.last_login ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}$'
          THEN (u.last_login::timestamp AT TIME ZONE 'UTC') AT TIME ZONE 'America/Guayaquil' END AS login_at,
        (SELECT max(stamp) AT TIME ZONE 'America/Guayaquil' FROM ra48.events ev
          WHERE ev.actor=m.uid AND ev.event='module_ready' AND ev.detail=s.version) AS verified_at,
        (u.password_temporal OR u.primer_ingreso) AS pending, k.moment,
        EXISTS(SELECT 1 FROM ra48.events ev WHERE ev.actor=m.uid AND ev.event='connection_report' AND ev.detail=k.moment) AS reported,
        a.status,a.current_position,a.resume_count,a.expires_at<=now() AS timed_out,
        r.scores,ans.done,ans.saved,ans.saved_at
      FROM ra48.study s JOIN ra48.members m ON m.version=s.version
      JOIN enrollments e ON e.id=m.enrollment AND e.student_user_id=m.uid AND e.status='active'
       AND e.course_id=s.course AND e.parallel_id=s.parallel AND e.cohort_id=s.cohort
      JOIN users u ON u.id=m.uid AND u.active AND u.role IN ('student','estudiante')
      LEFT JOIN profiles f ON f.user_id=m.uid
      CROSS JOIN (VALUES ('PRE'),('POST')) k(moment)
      LEFT JOIN ra48.results r ON r.uid=m.uid AND r.moment=k.moment
      LEFT JOIN assessment_attempts a ON a.id=r.attempt AND a.user_id=m.uid
        AND a.version_code=s.version AND a.assessment_kind='research' AND a.source_key=s.version||':'||k.moment
      LEFT JOIN LATERAL (SELECT count(*) FILTER(WHERE answer_json->>'choice' IS NOT NULL) AS done,
          count(*) AS saved,max(updated_at) AT TIME ZONE 'America/Guayaquil' AS saved_at
          FROM assessment_attempt_answers WHERE attempt_id=a.id) ans ON true
      WHERE s.version=%s ORDER BY student,m.uid,k.moment DESC""",(VERSION,))
    rows=cur.fetchall()
    if len(rows)!=2*info['total'] or len({r['uid'] for r in rows})!=info['total']:
        raise PermissionError()
    return info,period,rows

def summary(r):
    state={'submitted':'Entregada','in_progress':'En curso','expired':'Vencida',None:'Sin iniciar'}.get(r['status'],'Revisar')
    if state=='En curso' and r['timed_out']:state='Tiempo agotado'
    score=r['scores'] if r['status']=='submitted' else None
    return {'Estado':state,'Respondidas':str(r['done'])+'/20','Guardados':r['saved'],
        'Último guardado':r['saved_at'].strftime('%d/%m %H:%M:%S') if r['saved_at'] else '—',
        'Corte reportado':'Sí' if r['reported'] else '—','Reanudaciones':r['resume_count'] or 0,
        **{k:(str(score[i])+'/'+str(n) if score is not None else '—')
           for i,(k,n) in enumerate([('Total',20),('Básico',6),('Intermedio',8),('Avanzado',6)])}}

def show(st,data):
    from pathlib import Path
    info,period,rows=data
    st.title('Seguimiento individual · 4-8')
    st.caption('Cálculo I  /  '+period['code']+'  /  RA48-v1 · Solo lectura')
    st.info('Pretest y postest cerrados. Este panel no permite iniciar evaluaciones.' if info['phase']=='CERRADO' else 'Fase actual · '+info['phase'])
    a,b,c=st.columns(3)
    a.metric('Matrículas verificadas',str(info['total'])+' de 29')
    b.metric('Primer ingreso o clave temporal',sum(bool(r['pending']) for r in rows if r['moment']=='PRE'))
    c.metric('Entregas',sum(r['status']=='submitted' for r in rows))
    tab,setup,consent=st.tabs(['Estudiantes','Activación','Consentimiento'])
    with tab:
        st.button('Actualizar datos',key='ra48_refresh')
        from datetime import datetime
        from zoneinfo import ZoneInfo
        today=datetime.now(ZoneInfo('America/Guayaquil')).date()
        group=[r for r in rows if r['moment']=='PRE']
        def stamp(v):
            return v.strftime('%d/%m/%Y %H:%M') if v else 'Sin registro'
        def seen(r,key):
            return bool(r[key] and r[key].date()==today)
        st.write(f"Ingresos de hoy · {sum(seen(r,'login_at') for r in group)} de {len(group)}")
        st.caption('Hora de Ecuador. Una sesión que continúa abierta no genera otro ingreso. El acceso al módulo se registra desde esta actualización al ver Acceso verificado con las pruebas cerradas.')
        filters={
            'Todo el grupo':lambda r:True,
            'Sin ingreso hoy':lambda r:not seen(r,'login_at'),
            'Sin ingreso registrado':lambda r:not r['login_at'],
            'Cambio de clave pendiente':lambda r:r['pending'],
            'Sin verificación del módulo hoy':lambda r:not seen(r,'verified_at')}
        mode=st.selectbox('Mostrar accesos',list(filters),key='ra48_filter_access')
        filtered=[r for r in group if filters[mode](r)]
        if filtered:
            st.dataframe([{'Estudiante':r['student'],'Último ingreso':stamp(r['login_at']),'Cambio de clave':'Pendiente' if r['pending'] else 'Listo','Acceso verificado':stamp(r['verified_at'])} for r in filtered],hide_index=True)
        else:
            st.success('Ningún estudiante con este filtro.')
        people={r['uid']:r['student'] or 'Sin nombre' for r in rows}
        labels={u:f"{i:02d} · {v}" for i,(u,v) in enumerate(people.items(),1)}
        who=st.selectbox('Estudiante',list(labels),format_func=labels.get,key='ra48_person',index=None,placeholder='Selecciona para ver el detalle')
        if who in labels:
            pair=[r for r in rows if r['uid']==who]
            st.caption('Primer ingreso o cambio de contraseña pendiente' if pair[0]['pending'] else 'Sin cambio de contraseña pendiente')
            for r in pair:
                v=summary(r)
                st.subheader(('Pretest' if r['moment']=='PRE' else 'Postest')+' · '+v['Estado'])
                st.progress(min(1.,r['done']/20),text=v['Respondidas']+' respondidas')
                st.write(f"Último guardado · {v['Último guardado']}  |  Pregunta · {r['current_position']+1 if r['current_position'] is not None else '—'}  |  Reanudaciones · {v['Reanudaciones']}")
                st.write('   ·   '.join(k+' '+v[k] for k in ('Básico','Intermedio','Avanzado','Total')))
        moment=st.radio('Resumen del grupo',['Pretest','Postest'],horizontal=True)
        st.dataframe([{'Estudiante':labels[r['uid']],**summary(r)} for r in rows if r['moment']==('PRE' if moment=='Pretest' else 'POST')],hide_index=True)
        st.caption('Hora de Ecuador. Guardados cuenta preguntas con registro, incluidas omisiones. Una reanudación indica que se recuperó un intento en otra sesión. No demuestra un corte de red. Los cortes se muestran solo si el estudiante los reporta. Los guiones indican que todavía no hay datos.')
    with setup:
        st.subheader('Revisión previa a la activación')
        if not period['start_date'] or not period['end_date']:
            st.warning('Período sin fechas completas.')
        else:
            st.write(f"Vigencia · {period['start_date']:%d/%m/%Y} al {period['end_date']:%d/%m/%Y}")
        for label,key in [('Período','period_status'),('Curso','course_status')]:
            st.write(label+' · '+{'draft':'Borrador','active':'Activo','closed':'Cerrado'}.get(info[key],'Revisar'))
        st.warning(f"El período abarca {period['shared']} cursos. Coordina su activación con administración académica.")
        st.write('Revisar la matrícula pendiente por el canal institucional, comprobar los accesos y confirmar el calendario. La apertura de cada prueba requiere una decisión separada.')
    with consent:
        st.info('La casilla es voluntaria. Las decisiones individuales son privadas.')
        st.write((Path(__file__).parent/'consent_review.txt').read_text(encoding='utf8'))
