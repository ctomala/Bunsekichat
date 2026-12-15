"""Banco y corrección privados de RA48. El llamador autentica y persiste el estado."""
import hashlib,json
from pathlib import Path
import os,base64,zlib
from contextvars import ContextVar
private_payload=ContextVar("ra48_private_payload",default=None)
def read_bank(cur):
    cur.execute("SELECT payload,sha256 FROM ra48.private_bank WHERE version=%s", (C['version'],))
    row=cur.fetchone()
    if not row or row['sha256']!="9eb3dd749db4aec3b427021c824c798dce9d51b2f784bf6c56b49d65eaba6db2":
        raise ValueError("Banco privado no disponible")
    private_payload.set(row['payload'])
    validar()
ROOT=Path(__file__).parent
C=json.loads((ROOT/'estudio.json').read_text(encoding='utf8'))
def validar():
    for f in (C['pre'],C['post']):
        qs=banco(f)
        assert len(qs)==20 and len({q['item_code'] for q in qs})==20
        assert all(len(set(q['options']))==4 and q['correct_answer'] in q['options'] for q in qs)
def banco(form):
    try:
        raw=zlib.decompress(base64.b64decode(private_payload.get() or os.environ["RA48_BANK_B64"],validate=True))
        if hashlib.sha256(raw).hexdigest()!="9eb3dd749db4aec3b427021c824c798dce9d51b2f784bf6c56b49d65eaba6db2":
            raise ValueError()
        return json.loads(raw)[form]
    except Exception:
        raise ValueError("Banco privado no disponible") from None

def puntuar(form,respuestas,*,entrega_valida=True):
    if entrega_valida is not True: raise ValueError("Intento sin entrega válida")
    validar()
    qs=banco(form)
    if set(respuestas)!={q['item_code'] for q in qs}:raise ValueError('Formulario incompleto')
    bits=[]
    for q in qs:
        a=respuestas[q['item_code']]
        if a is not None and a not in q['options']:raise ValueError('Opción desconocida')
        bits.append(int(a==q['correct_answer']))
    return [sum(bits),sum(bits[:6]),sum(bits[6:14]),sum(bits[14:])]
def pista(error,fallos,aciertos_seguidos):
    if aciertos_seguidos>=2:return 'Retira la ayuda y solicita una transferencia sin pistas.'
    if fallos>=3:return 'Derivar al docente y registrar la dificultad.'
    pistas={
    'incremento':('¿Qué distancia horizontal separa los dos puntos?','Escribe primero el valor final menos el inicial en ambos ejes.'),
    'algebra':('¿Qué términos se anulan al restar?','Expande el cuadrado completo y factoriza el incremento antes de dividir.'),
    'limite':('¿Se necesita evaluar el cociente en cero?','Simplifica para incrementos no nulos y solo después examina la tendencia.'),
    'lateralidad':('¿Qué cambia al acercarte por la izquierda?','Construye dos cocientes con incrementos de signo opuesto y compara sus límites.'),
    'transferencia':('¿En qué unidades se mide la razón?','Distingue la magnitud acumulada de su cambio por unidad de tiempo.')}
    if error not in pistas:return 'Pide al estudiante que explique su primer paso y solicita revisión docente.'
    return pistas[error][int(fallos>=2)]
