from contextlib import contextmanager
from psycopg2.extras import RealDictCursor, Json
from bunseki import assessment_attempts as engine
from .servidor import C, validar, banco, puntuar, private_payload, read_bank

VERSION = 'RA48-v1'
PARALLEL = 'PMF-S-MA-4-8'
PHASES = ('CERRADO','PRE','INTERVENCION','POST','FIN')
SOURCE = 'COHORTE_INVESTIGACION_CALCULOI_2026'
BANK = 'a1096b697fd4671b90c332887df692613090460b7e6ba9d1faf826eb9c47fc1e'

def require(ok):
    if not ok:
        raise PermissionError('Acceso o estado de RA48 no válido')

@contextmanager
def transaction(connect):
    db = connect()
    token=private_payload.set(None)
    try:
        db.autocommit = False
        with db, db.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SET LOCAL search_path = pg_catalog, public")
            cur.execute("SET LOCAL lock_timeout='5s'")
            yield cur
    finally:
        private_payload.reset(token)
        db.close()

def one(cur, sql, args=()):
    cur.execute(sql,args)
    row=cur.fetchone()
    require(row is not None)
    return row

def audit(cur, uid, event, detail):
    cur.execute('INSERT INTO ra48.events(actor,event,detail) VALUES (%s,%s,%s)',(uid,event,detail))

def check_bank():
    require((C['version'],C['bank_sha256'],C['pre'],C['post'],C['minutes'],C['attempts']) ==
            (VERSION,BANK,'PRE-A','POST-B',50,1))
    validar()

def access(cur, uid, teacher=False, exclusive=False, preparation=False):
    lock=' FOR UPDATE OF s' if exclusive else ' FOR SHARE OF s'
    role_sql = """
        JOIN teachers t ON t.user_id=u.id AND t.status='active'
        JOIN teacher_courses tc ON tc.course_id=s.course AND tc.teacher_id=t.id
        JOIN teacher_parallels tp ON tp.parallel_id=s.parallel AND tp.teacher_id=t.id
        WHERE u.role IN ('teacher','docente')
    """ if teacher else """
        JOIN ra48.members m ON m.uid=u.id AND m.version=s.version
        JOIN enrollments e ON e.id=m.enrollment AND e.student_user_id=u.id
          AND e.course_id=s.course AND e.parallel_id=s.parallel AND e.cohort_id=s.cohort
        WHERE e.status='active' AND u.role IN ('student','estudiante')
    """
    study=one(cur,"""SELECT s.*,u.password_temporal,u.primer_ingreso FROM ra48.study s
        JOIN academic_periods ap ON ap.id=s.period AND (ap.status='active' OR (%s AND s.phase='CERRADO' AND ap.status='draft'))
        JOIN courses c ON c.id=s.course AND c.academic_period_id=ap.id AND (c.status='active' OR (%s AND s.phase='CERRADO' AND c.status='draft'))
        JOIN subjects sub ON sub.id=c.subject_id AND sub.active AND sub.name='Cálculo I'
        JOIN parallels p ON p.id=s.parallel AND p.course_id=c.id AND p.active
        JOIN cohorts h ON h.id=s.cohort AND h.parallel_id=p.id AND h.course_id=c.id
        JOIN users u ON u.id=%s AND u.active
    """+role_sql+""" AND h.status='active' AND h.research_group='Experimental'
        AND h.code='RA48-v1' AND p.code=%s AND s.bank=%s AND s.version=%s
    """+lock,(preparation,preparation,uid,PARALLEL,BANK,VERSION))

    read_bank(cur)
    check_bank()
    return study

def consent_information():
    from pathlib import Path
    return Path(__file__).with_name('consent_review.txt').read_text(encoding='utf8').strip()

def current_consent(cur,uid):
    student(cur,uid)
    cur.execute('SELECT accepted FROM ra48.decisions WHERE uid=%s ORDER BY id DESC LIMIT 1',(uid,))
    row=cur.fetchone()
    return bool(row and row['accepted'])

def advance(cur,uid,expected):
    s=access(cur,uid,True,True)
    require(expected==s['phase'] and expected!='FIN')
    if expected=='CERRADO':
        require(bool(consent_information()))
    if expected=='INTERVENCION':
        from .practice import current, pending
        row=current(cur)
        require(row and row['lesson']==2 and row['elapsed']>=3000 and not pending(cur))
    nxt=PHASES[PHASES.index(expected)+1]
    if expected in ('PRE','POST'):
        require(not one(cur,"""SELECT EXISTS(SELECT FROM ra48.results r JOIN assessment_attempts a
            ON r.attempt=a.id WHERE moment=%s AND a.status='in_progress'
            AND a.expires_at>clock_timestamp()) AS pending""",(expected,))['pending'])
        cur.execute("""UPDATE assessment_attempts a SET status='expired'
            FROM ra48.results r WHERE a.id=r.attempt AND r.moment=%s AND a.status='in_progress'""",(expected,))
    cur.execute('UPDATE ra48.study SET phase=%s WHERE version=%s',(nxt,VERSION))
    audit(cur,uid,'phase',expected+' > '+nxt)

def student(cur,uid):
    s=access(cur,uid)
    require(not s['password_temporal'] and not s['primer_ingreso'])
    return s

def decision(cur,uid,accepted,text):
    student(cur,uid)
    require(type(accepted) is bool and text.strip())
    cur.execute('INSERT INTO ra48.decisions(uid,accepted,document) VALUES (%s,%s,%s)',(uid,accepted,text))

def attempt(cur,uid,phase,action='view',code=None,choice=None,confirm=False,revision=None,position=None):
    s=student(cur,uid)
    require(phase in ('PRE','POST') and s['phase']==phase)
    require(action in ('view','start','save','submit','move','resume','report'))
    if phase=='POST':
        one(cur,"SELECT 1 FROM ra48.results WHERE uid=%s AND moment='PRE' AND scores IS NOT NULL",(uid,))
    key=VERSION+':'+phase
    form=C[phase.lower()]
    params=dict(user_id=uid)
    db=cur.connection
    cur.execute('SELECT pg_advisory_xact_lock(4823,%s)',(uid,))
    cur.execute("""SELECT a.*,r.confirmed,r.revision FROM ra48.results r JOIN assessment_attempts a ON a.id=r.attempt
        WHERE r.uid=%s AND r.moment=%s AND a.user_id=r.uid AND a.source_key=%s
        AND a.version_code=%s AND a.assessment_kind='research' FOR UPDATE OF a,r""",(uid,phase,key,VERSION))
    a=cur.fetchone()
    if not a:
        if action in ('view','resume'):return {'state':'ready'}
        require(action=='start')
        row=engine.get_or_create_attempt(db,**params,assessment_kind='research',source_key=key,
            version_code=VERSION,metadata={'form':form,'bank':BANK})
        require(row['metadata_json']=={'form':form,'bank':BANK})
        a=one(cur,"""UPDATE assessment_attempts SET expires_at=started_at+interval '50 minutes'
            WHERE id=%s AND expires_at IS NULL RETURNING *""",(row['id'],))
        cur.execute('INSERT INTO ra48.results(attempt,uid,moment) VALUES (%s,%s,%s)',(a['id'],uid,phase))
    require(a['metadata_json']=={'form':form,'bank':BANK})
    if a['status']!='in_progress':
        require(action in ('view','resume'))
        return {'state':a['status']}
    params['attempt_id']=a['id']
    now=one(cur,'SELECT clock_timestamp() AS t')['t']
    elapsed=max(0,int((now-a['started_at']).total_seconds()))
    expired=now>=a['expires_at']
    questions=banco(form)
    opts={q['item_code']:q['options'] for q in questions}
    rev=a.get('revision',0)
    pos=a['current_position']
    if expired and action!='submit':
        return {'state':'timeout','revision':rev}
    if action=='resume':
        engine.resume_attempt(db,attempt_id=a['id'],user_id=uid)
    if action=='report':
        audit(cur,uid,'connection_report',phase)
    if action in ('move','save','submit'):
        require(revision==rev)
        if action!='submit':
            rev=one(cur,'UPDATE ra48.results SET revision=revision+1 WHERE attempt=%s RETURNING revision',(a['id'],))['revision']
    if action=='move':
        require(type(position) is int and 0<=position<20)
        pos=position
        cur.execute('''UPDATE assessment_attempts SET current_position=%s,last_activity_at=clock_timestamp(),
           updated_at=clock_timestamp(),elapsed_seconds=GREATEST(elapsed_seconds,%s) WHERE id=%s''',(pos,elapsed,a['id']))
    if action=='save':
        require(code in opts and (choice is None or choice in opts[code]))
        pos=list(opts).index(code)
        engine.save_attempt_answer(db,**params,current_position=pos,question_key=code,answer_payload={'choice':choice},elapsed_seconds=elapsed)
    answers=engine.load_attempt_progress(db,**params)['answers_by_key']
    selected={k:v['answer_json']['choice'] for k,v in answers.items()}
    require(all(k in opts and (v is None or v in opts[k]) for k,v in selected.items()))
    if action=='submit':
        require(confirm is True)
        complete={k:selected.get(k) for k in opts}
        missing=sum(v is None for v in complete.values())
        scores=puntuar(form,complete)
        engine.submit_attempt(db,**params,elapsed_seconds=min(elapsed,3000))
        cur.execute('UPDATE ra48.results SET scores=%s,omissions=%s,confirmed=true WHERE attempt=%s',
                    (Json(scores),missing,a['id']))
        audit(cur,uid,'submit',phase+(':deadline' if expired else ':manual'))
        return {'state':'submitted'}
    return dict(state='open',choices=selected,deadline=a['expires_at'],position=pos,revision=rev,
                seconds=max(0,int((a['expires_at']-now).total_seconds())),
                items=[{k:q[k] for k in ('item_code','question','options')} for q in questions])
