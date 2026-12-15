"""Tutor de práctica local. Sin red, archivos, herramientas ni acceso al banco de pruebas."""
VERSION = 'RA48-practica-1'
SKILLS = {
    'incremento': 'Cambio horizontal y vertical',
    'algebra': 'Expansión y simplificación',
    'limite': 'Valor puntual y límite',
    'lateralidad': 'Existencia bilateral',
    'transferencia': 'Tasa instantánea y unidades',
}
LESSONS = {
    1: ('De la secante a la tangente',
        'Compara las pendientes para h = −0,1 y h = 0,1 en x = 5 con y = x² − 2x. ¿Qué valor anticipas?',
        'El docente obtiene 8 + h a partir de la resta y explica por qué h no puede valer cero al dividir.',
        ('incremento','algebra','limite')),
    2: ('Existencia y transferencia',
        'Sin tutor, compara la forma de |x − 5| con una parábola en el vértice. ¿Coinciden las pendientes laterales?',
        'Contrasten los límites laterales. Para V(t) = 5t² − 2t + 7 litros, expliquen por qué el límite en 2 segundos vale 18 L/s.',
        ('lateralidad','transferencia')),
}

def item(skill,n):
    """Opciones de razonamiento. El error asociado es una hipótesis para contrastar."""
    a=6+n
    if skill=='incremento':
        stem=f'Una secante une ({a}, 7) y ({a+3}, 19). ¿Cómo calculas su pendiente?'
        options=['(19 − 7) / 3, porque divido los cambios','3 / (19 − 7), porque divido el avance por la altura','19 − 7, porque uso solo el cambio vertical']
        errors=['inversión de los ejes','falta el cambio horizontal']
        hints=['¿Qué eje representa la variable independiente?','En (1, 4) y (3, 10), la subida es 6 y el avance 2. Divide la subida por el avance.']
    elif skill=='algebra':
        stem=f'Para f(x)=x²−x en x={a}, ¿cuál es el numerador f({a}+h)−f({a})?'
        options=[f'{2*a-1}h + h², al incluir el término cruzado','h² − h, al elevar cada sumando por separado',f'{2*a}h + h², al cancelar todo el término lineal']
        errors=['omisión del término cruzado','pérdida del cambio lineal']
        hints=['¿Qué dos productos contienen exactamente una h?','Desarrolla (4+h)² como 16+8h+h². En la parte lineal, −(4+h)+4 deja −h.']
    elif skill=='limite':
        stem=f'Para h distinto de cero, la pendiente secante es ({a}h − 2h²)/h. ¿Qué ocurre cuando h tiende a cero?'
        options=[f'Tiende a {a}, porque simplifico antes de tomar el límite','No existe, porque al sustituir obtengo 0/0','Vale cero, porque el numerador se acerca a cero']
        errors=['confusión entre valor puntual y límite','se ignora el denominador']
        hints=['¿Qué valores de h importan al estudiar la tendencia?','Para h distinto de cero, (9h + h²)/h es 9 + h. Observa qué término desaparece al acercarte a cero.']
    elif skill=='lateralidad':
        stem=f'En x={a}, el cociente de g(x)={a}|x−{a}| es {a}|h|/h. ¿Existe la derivada?'
        options=[f'No, las pendientes son −{a} y {a}',f'Sí, vale {a} porque tomo incrementos positivos','Sí, vale cero porque promedio las pendientes']
        errors=['solo se considera un lado','se promedian límites distintos']
        hints=['¿Qué signo tiene |h|/h cuando h es negativo?','Para 4|h|/h calcula el valor en −0,1 y 0,1. El límite bilateral exige coincidencia.']
    elif skill=='transferencia':
        stem=f'La masa M(t)={a}t²+1 se mide en gramos y t en segundos. En t=2, el cociente es {4*a}+{a}h. ¿Qué representa su límite?'
        options=[f'La masa aumenta a {4*a} g/s en ese instante',f'La masa es {4*a+1} g en ese instante y esa es la tasa',f'La tasa es {4*a} g, sin unidad temporal']
        errors=['se confunde cantidad con tasa','unidades incompatibles']
        hints=['¿Qué magnitud cambia y respecto a qué variable?','Si una longitud cambia 12 cm en 3 s, la razón se expresa en cm/s. Conserva el cociente de unidades al tomar el límite.']
    else:
        raise ValueError('Habilidad desconocida')
    shift=(n+list(SKILLS).index(skill)+1)%3
    values=list(zip(options,[None]+errors))
    values=values[shift:]+values[:shift]
    return stem,values,hints

def challenge(session,exit_task):
    if session==1:
        if exit_task:
            return ('Una pendiente secante vale 11 − 3h para h distinto de cero. ¿Qué justifica la pendiente tangente?',
                    ['Sustituir en el cociente original aunque se divida por cero','El límite bilateral es 11','La secante siempre es horizontal'],1)
        return ('Una rampa tiene altura y=3x². Para x=1, ¿cómo cambia la pendiente secante al hacer h cada vez menor en valor absoluto?',
                ['6+3h se acerca a 6','3+h se acerca a 3','9h se acerca a 0'],0)
    if exit_task:
        return ('Una distancia tiene cocientes laterales de 2 y 5 metros por segundo en un instante. ¿Qué concluyes?',
                ['La velocidad es 3,5 m/s','La velocidad es 5 m/s','No hay velocidad instantánea bilateral'],2)
    return ('Un sensor registra carga en culombios. Ambas razones laterales tienden a −3 cuando el tiempo se mide en segundos. ¿Cómo lo interpretas?',
            ['Hay −3 culombios acumulados','La carga disminuye a 3 culombios por segundo','No existe la tasa porque es negativa'],1)

def support(skill,failures,autonomous):
    if failures>=3:
        return 'Solicita revisión docente. Explica el primer paso de tu razonamiento.'
    if failures:
        return item(skill,0)[2][failures-1]
    if autonomous>=2:
        return 'Dos aciertos sin ayuda. Resuelve ahora un problema nuevo sin pistas.'
    return ''
