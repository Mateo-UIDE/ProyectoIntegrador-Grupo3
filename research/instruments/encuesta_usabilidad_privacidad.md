# Instrumento 2 – Encuesta de usabilidad (SUS) y percepción de privacidad

**Para qué sirve:** medir la percepción de los usuarios (RNF-05) y aportar evidencia al análisis de
Tecnología y Sociedad. Complementa las mediciones técnicas automáticas (Instrumento 1).

**Cómo se aplica:**
1. Cada participante usa ChatCorp unos 10 minutos con este guion: registrarse, iniciar sesión, enviar
   2 mensajes en #general, abrir un chat privado con un compañero, enviar un mensaje privado y cerrar sesión.
2. Al terminar responde el formulario (Google Forms o Microsoft Forms) con estas preguntas.
3. Se exportan las respuestas a CSV con las columnas de `../data/plantilla_encuesta_sus.csv`, se guarda
   como `../data/encuesta_sus.csv` y se ejecuta `python3 research/analysis/analisis.py`.

**Muestra mínima recomendada:** 12 participantes, la mitad de cada sede (estudiantes del curso que actúan
como empleados). Muestreo por conveniencia; se declara como limitación.

**Consentimiento (primera pantalla del formulario):** "Esta encuesta es anónima y forma parte de un
proyecto académico de la UIDE. No se recogen nombres, correos ni datos que permitan identificarle. Puede
abandonarla en cualquier momento. ¿Acepta participar?" (Sí/No; con "No" el formulario termina).
Esto aplica los principios de consentimiento y minimización de la LOPDP.

## Sección A – Datos de contexto (sin datos personales)
- `sede`: Matriz / Sucursal
- `experiencia`: ¿Con qué frecuencia usa aplicaciones de chat en el trabajo o los estudios? (1 = nunca … 5 = a diario)

## Sección B – System Usability Scale (Brooke, 1996), escala 1 a 5
(1 = Totalmente en desacuerdo, 5 = Totalmente de acuerdo)

| Columna | Ítem |
|---|---|
| sus1 | Creo que me gustaría usar este sistema con frecuencia. |
| sus2 | Encontré el sistema innecesariamente complejo. |
| sus3 | Pensé que el sistema era fácil de usar. |
| sus4 | Creo que necesitaría ayuda de una persona técnica para poder usar este sistema. |
| sus5 | Las funciones del sistema estaban bien integradas. |
| sus6 | Pensé que había demasiada inconsistencia en el sistema. |
| sus7 | Imagino que la mayoría de las personas aprendería a usar este sistema muy rápido. |
| sus8 | Encontré el sistema muy incómodo de usar. |
| sus9 | Me sentí muy seguro/a usando el sistema. |
| sus10 | Necesité aprender muchas cosas antes de poder usar el sistema. |

Puntaje: ((sus1+sus3+sus5+sus7+sus9 − 5) + (25 − (sus2+sus4+sus6+sus8+sus10))) × 2,5 → de 0 a 100.
Referencia: 68 es el promedio de la industria.

## Sección C – Percepción de privacidad y confianza (1 a 5)

| Columna | Ítem |
|---|---|
| priv1 | Confío en que mis mensajes privados solo los leen sus destinatarios. |
| priv2 | Me queda claro qué datos guarda el sistema sobre mí. |
| priv3 | Me parece adecuado que las acciones de los administradores queden registradas. |
| priv4 | Preferiría usar ChatCorp antes que WhatsApp para temas de trabajo. |
| acc1 | Pude leer los textos con comodidad (tamaño y contraste). |
| acc2 | Pude usar el sistema solo con el teclado (Tab, Enter). *(opcional)* |

## Sección D – Pregunta abierta
- `comentario`: ¿Qué cambiaría del sistema? (texto libre, opcional; sin datos personales)
