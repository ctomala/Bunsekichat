"""Gestión transaccional de la práctica. El tutor solo recibe códigos de habilidad y contadores."""
from .service import access,student,require,one,audit
from .tutor import VERSION,LESSONS,SKILLS,item,challenge,support

ACTIONS=('Revisión del procedimiento','Ejemplo alternativo','Aclaración conceptual','Diagnóstico descartado')
def current(cur):
    cur.execute("""SELECT lesson,version,opened,clock_timestamp() AS now,
        floor(extract(epoch FROM clock_timestamp()-opened))::int AS elapsed
        FROM ra48.lessons ORDER BY lesson DESC LIMIT 1""")
    row=cur.fetchone()
    if row:require(row['version']==VERSION)
    return row

def pending(cur):
    cur.execute('''SELECT l.id,l.lesson,l.skill,l.hypothesis FROM ra48.learning l
        WHERE l.aid_after=3 AND NOT EXISTS(SELECT FROM ra48.learning r
        WHERE r.uid=l.uid AND r.lesson=l.lesson AND r.revision>l.revision AND r.intervention IS NOT NULL)
        ORDER BY l.id''')
    return cur.fetchall()

def open_lesson(cur,uid,number):
    require(access(cur,uid,True,True)['phase']=='INTERVENCION')
    require(not pending(cur))
    last=current(cur)
    require(number==1 if not last else number==2 and last['lesson']==1 and last['elapsed']>=3000)
    cur.execute('INSERT INTO ra48.lessons(lesson,teacher,version) VALUES (%s,%s,%s)',(number,uid,VERSION))
    audit(cur,uid,'lesson',str(number)+' '+VERSION)

def dashboard(cur,uid):
    require(access(cur,uid,True)['phase']=='INTERVENCION')
    cur.execute("""SELECT lesson,skill,count(*) AS respuestas,
        count(*) FILTER(WHERE correct) AS aciertos,
        count(*) FILTER(WHERE correct AND autonomous) AS sin_ayuda,
        count(*) FILTER(WHERE aid_after=3) AS derivaciones,
        sum(active_seconds) AS segundos_estimados FROM ra48.learning
        WHERE answer IS NOT NULL GROUP BY lesson,skill ORDER BY lesson,skill""")
    stats=cur.fetchall()
    return current(cur),stats,pending(cur)

def review(cur,uid,ticket,action):
    require(access(cur,uid,True,True)['phase']=='INTERVENCION' and action in ACTIONS)
    require(any(r['id']==ticket for r in pending(cur)))
    p=one(cur,"""SELECT p.*,l.skill,l.task FROM ra48.learning l
        JOIN ra48.progress p USING(uid,lesson) WHERE l.id=%s AND l.aid_after=3 FOR UPDATE OF p""",(ticket,))
    cur.execute("""UPDATE ra48.progress SET failures=0,guided=true,revision=revision+1,
        last_seen=clock_timestamp() WHERE uid=%s AND lesson=%s""",(p['uid'],p['lesson']))
    cur.execute("""INSERT INTO ra48.learning(uid,lesson,revision,version,skill,task,
        aid_before,aid_after,autonomous,active_seconds,intervention,teacher)
        VALUES(%s,%s,%s,%s,%s,%s,3,0,false,0,%s,%s)""",
        (p['uid'],p['lesson'],p['revision']+1,VERSION,p['skill'],p['task'],action,uid))

def classify(row,p):
    n=row['lesson']
    if row['elapsed']>=2700:
        stem,options,key=challenge(n,True)
        return 'salida',stem,options,key,{}
    if p['transfer']:
        stem,options,key=challenge(n,False)
        return 'reto',stem,options,key,{}
    skills=LESSONS[n][3]
    if p['step']>=len(skills)*3:
        return None
    skill=skills[p['step']//3]
    stem,values,_=item(skill,p['step']%3)
    return skill,stem,[x[0] for x in values],next(i for i,v in enumerate(values) if v[1] is None),dict(enumerate(v[1] for v in values))

def practice(cur,uid,token=None,answer=None):
    require(student(cur,uid)['phase']=='INTERVENCION')
    row=current(cur)
    if not row or row['elapsed']>=3000:
        require(token is None)
        return {'state':'waiting'}
    n=row['lesson']
    age=row['elapsed']
    data={'lesson':n,'seconds':3000-age}
    if age<1500:
        require(token is None)
        return dict(data,state='class',text=LESSONS[n][1 if age<600 else 2])
    cur.execute('INSERT INTO ra48.progress(uid,lesson) VALUES(%s,%s) ON CONFLICT DO NOTHING',(uid,n))
    p=one(cur,'SELECT * FROM ra48.progress WHERE uid=%s AND lesson=%s FOR UPDATE',(uid,n))
    row=current(cur)
    require(row['lesson']==n and row['elapsed']<3000)
    if p['finished']:
        require(token is None)
        return dict(data,state='done')
    if p['failures']==3 and row['elapsed']<2700:
        require(token is None)
        t=one(cur,'SELECT id FROM ra48.learning WHERE uid=%s AND lesson=%s AND aid_after=3 ORDER BY id DESC LIMIT 1',(uid,n))
        return dict(data,state='teacher',ticket=t['id'])
    task=classify(row,p)
    if task is None:
        require(token is None)
        return dict(data,state='pause')
    skill,stem,options,key,errors=task
    independent=skill in ('reto','salida')
    task_id=f"{n}-{skill}-{p['step']}"
    expected=f"{task_id}-{p['revision']}"
    level=0 if independent else (p['failures'] or (3 if p['guided'] else 0))
    if token is None:
        require(answer is None)
        hint='' if independent else support(skill,p['failures'],0)
        hypothesis=None
        if hint:
            hypothesis=one(cur,'SELECT hypothesis FROM ra48.learning WHERE uid=%s AND lesson=%s AND revision=%s',
                           (uid,n,p['revision']))['hypothesis']
        return dict(data,state='task',token=expected,skill=skill,stem=stem,options=options,hint=hint,hypothesis=hypothesis)
    require(token==expected and type(answer) is int and 0<=answer<len(options))
    ok=answer==key
    step=p['step']
    streak=p['streak']+1 if ok and level==0 and not independent else 0
    failures=0 if ok or independent else p['failures']+1
    step+=int(ok and not independent)
    transfer=streak>=2 and not p['transferred']
    if step%3==0 or transfer:
        streak=0
    seconds=max(0,min(90,int((row['now']-p['last_seen']).total_seconds())))
    if p['failures']==3:seconds=0
    cur.execute("""INSERT INTO ra48.learning(uid,lesson,revision,version,skill,task,answer,correct,
        hypothesis,aid_before,aid_after,autonomous,active_seconds)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (uid,n,p['revision']+1,VERSION,skill,task_id,answer,ok,errors.get(answer),level,failures,level==0,seconds))
    cur.execute("""UPDATE ra48.progress SET step=%s,failures=%s,streak=%s,transfer=%s,
        transferred=transferred OR %s,guided=false,finished=%s,revision=revision+1,last_seen=clock_timestamp()
        WHERE uid=%s AND lesson=%s""",(step,failures,streak,transfer,skill=='reto',skill=='salida',uid,n))
    return {'correct':ok,'message':support(skill,failures,2 if transfer else 0) if not independent else ''}
