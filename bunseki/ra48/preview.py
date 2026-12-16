"""Read-only preparation for the assigned instructor, including draft periods."""
import os
import psycopg2
from .service import transaction, one, VERSION, PARALLEL, BANK
from .servidor import read_bank, banco

def status(cur,uid,closed_only=True):
    cur.execute("SET TRANSACTION READ ONLY")
    row=one(cur,"""SELECT s.phase,c.status AS course_status,ap.status AS period_status,
      (SELECT count(*) FROM ra48.members m JOIN public.enrollments e ON e.id=m.enrollment
       JOIN public.users a ON a.id=m.uid AND a.active AND a.role IN ('student','estudiante')
       WHERE m.version=s.version AND e.student_user_id=m.uid AND e.cohort_id=s.cohort
       AND e.course_id=s.course AND e.parallel_id=s.parallel AND e.status='active') AS total
      FROM ra48.study s JOIN public.courses c ON c.id=s.course
      JOIN public.academic_periods ap ON ap.id=s.period AND ap.id=c.academic_period_id
      JOIN public.parallels p ON p.id=s.parallel AND p.course_id=c.id AND p.active
      JOIN public.teacher_parallels tp ON tp.parallel_id=p.id
      JOIN public.teacher_courses tc ON tc.course_id=c.id AND tc.teacher_id=tp.teacher_id
      JOIN public.teachers t ON t.id=tc.teacher_id AND t.status='active'
      JOIN public.users u ON u.id=t.user_id AND u.active AND u.role IN ('teacher','docente')
      WHERE u.id=%s AND s.version=%s AND s.bank=%s AND p.code=%s AND (NOT %s OR s.phase='CERRADO')""",
      (uid,VERSION,BANK,PARALLEL,closed_only))
    read_bank(cur)
    return row,len(banco('PRE-A')),len(banco('POST-B'))

def preview(st,connect,user):
    if user.get('role') not in ('teacher','docente') or user.get('password_temporal') or user.get('primer_ingreso'):
        return
    try:
        with transaction(connect) as cur:
            row,pre,post=status(cur,int(user['id']))
    except PermissionError:
        return
    except (ValueError,KeyError,psycopg2.Error,RuntimeError):
        st.sidebar.warning("No se pudo comprobar la preparación de RA48. Evaluaciones bloqueadas.")
        return
    with st.sidebar.expander('Cálculo I · 4-8 · Preparación'):
        st.write('Pretest y postest cerrados')
        st.write(f"Matrícula verificada · {row['total']} de 29")
        st.write(f"Banco validado · {pre} preguntas de pretest y {post} de postest")
        if row['period_status']!='active' or row['course_status']!='active':
            st.caption('Período o curso pendiente de activación')
        if not os.environ.get('RA48_APPROVED_INFORMATION','').strip():
            st.caption('Consentimiento en revisión · sin publicar')
        st.caption('RA48-v1 · 09 · Solo lectura')
    if st.sidebar.toggle('Seguimiento individual · 4-8',key=f"ra48_monitor_{user['id']}"):
        if st.sidebar.button('Cerrar sesión',key='ra48_monitor_logout'):
            st.session_state.clear()
            st.rerun()
        from .monitor import load,show
        try:
            with transaction(connect) as cur:
                data=load(cur,int(user['id']))
            show(st,data)
        except (PermissionError,ValueError,KeyError,psycopg2.Error,RuntimeError):
            st.error('No se pudo validar el seguimiento. Actualiza la sesión.')
        st.stop()
