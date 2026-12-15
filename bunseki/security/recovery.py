"""Recovery codes issued only by a reauthenticated administrator after identity review."""
from contextlib import closing
import hashlib
import secrets
import psycopg2
from .passwords import hash_password, verify_password

def stamp(value):
    return hashlib.sha256(value.encode()).hexdigest()

def issue(connect, actor, password, username, verified):
    if verified is not True or actor.get('role') != 'admin' or not password:
        raise PermissionError()
    with closing(connect()) as db:
        db.autocommit=False
        with db, db.cursor() as cur:
            cur.execute("SELECT password_hash FROM public.users WHERE id=%s AND active AND role='admin' FOR SHARE",(actor['id'],))
            admin=cur.fetchone()
            if not admin or not verify_password(password,admin['password_hash']):
                raise PermissionError()
            cur.execute("""SELECT id,password_hash FROM public.users WHERE username=%s AND active
                AND role IN ('teacher','docente','student','estudiante') FOR UPDATE""",(username.strip(),))
            targets=cur.fetchall()
            if len(targets)!=1:
                raise PermissionError()
            target=targets[0]
            cur.execute("UPDATE bunseki_recovery.codes SET revoked=clock_timestamp() WHERE account=%s AND used IS NULL AND revoked IS NULL",(target['id'],))
            token=secrets.token_urlsafe(32)
            cur.execute("INSERT INTO bunseki_recovery.codes(digest,account,issued_by,credential_stamp) VALUES(%s,%s,%s,%s)",
                        (stamp(token),target['id'],actor['id'],stamp(target['password_hash'])))
        return token

def redeem(connect,username,code,new,repeat):
    if not (12<=len(new)<=128 and new==repeat and new.strip() and len(code.strip())==43):
        raise ValueError()
    digest=stamp(code.strip())
    with closing(connect()) as db:
        db.autocommit=False
        with db, db.cursor() as cur:
            cur.execute("""SELECT u.id,u.password_hash,c.credential_stamp FROM public.users u
              JOIN bunseki_recovery.codes c ON c.account=u.id JOIN public.users a ON a.id=c.issued_by
              WHERE c.digest=%s AND u.username=%s AND u.active AND u.role IN ('student','estudiante','teacher','docente')
              AND a.active AND a.role='admin' AND c.used IS NULL AND c.revoked IS NULL AND c.expires>clock_timestamp()
              FOR UPDATE OF u""",(digest,username.strip()))
            row=cur.fetchone()
            if not row or stamp(row['password_hash'])!=row['credential_stamp'] or verify_password(new,row['password_hash']):
                raise PermissionError()
            encoded=hash_password(new)
            cur.execute("""UPDATE bunseki_recovery.codes SET used=clock_timestamp() WHERE digest=%s
                AND used IS NULL AND revoked IS NULL AND expires>clock_timestamp()""",(digest,))
            if cur.rowcount!=1:
                raise PermissionError()
            cur.execute("UPDATE public.users SET password_hash=%s,password_temporal=false,primer_ingreso=false WHERE id=%s",(encoded,row['id']))
            if cur.rowcount!=1:
                raise PermissionError()

def forgot(st,connect):
    with st.expander('Olvidé mi contraseña'):
        st.write('Si eres docente o estudiante, solicita un código al administrador de BunsekiChat. Debe verificar tu identidad por un canal institucional. El código dura 15 minutos y solo sirve una vez.')
        with st.form('recover_login',clear_on_submit=True):
            username=st.text_input('Usuario de la cuenta')
            code=st.text_input('Código de recuperación',type='password')
            new=st.text_input('Nueva contraseña de 12 a 128 caracteres',type='password')
            repeat=st.text_input('Repite la nueva contraseña',type='password')
            if st.form_submit_button('Guardar nueva contraseña'):
                try:
                    redeem(connect,username,code,new,repeat)
                except (PermissionError, ValueError, psycopg2.Error):
                    st.error('No se pudo cambiar la contraseña. Revisa el usuario, el código y que ambas claves coincidan y sean distintas de la anterior.')
                else:
                    st.success('Contraseña actualizada. Ingresa con la nueva clave.')

def admin_panel(st,connect,actor):
    if actor.get('role')!='admin':
        return
    with st.expander('Recuperación de acceso · docentes y estudiantes'):
        with st.form('issue_recovery',clear_on_submit=True):
            username=st.text_input('Usuario exacto de destino')
            verified=st.checkbox('Comprobé la identidad y la titularidad de esta cuenta por un canal institucional.')
            password=st.text_input('Confirma tu contraseña de administrador',type='password')
            if st.form_submit_button('Emitir código temporal'):
                try:
                    code=issue(connect,actor,password,username,verified)
                except (PermissionError,ValueError,psycopg2.Error):
                    st.error('No se pudo emitir el código. Verifica los datos y la autorización.')
                else:
                    st.warning('Entrégalo solo al titular por un canal privado. Caduca en 15 minutos y reemplaza el anterior.')
                    st.code(code)
