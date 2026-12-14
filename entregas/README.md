# Entregas por materia – Proyecto Integrador, Grupo 3 (ChatCorp)

El proyecto es **uno solo** (ChatCorp) y cada materia evalúa una parte. El código y los archivos están
organizados por componente para que el sistema funcione tal cual. Esta carpeta es el índice: indica a cada
docente dónde está lo que le corresponde.

| # | Materia | Guía de la materia | Carpetas principales | Informe final | Estado |
|---|---|---|---|---|---|
| 1 | Programación Orientada a Objetos | [01_POO.md](01_POO.md) | `app-go/`, `auth-service/` | [`docs/informes/POO_Informe_Tecnico_Final.pdf`](../docs/informes/POO_Informe_Tecnico_Final.pdf) | Listo |
| 2 | Redes | [02_Redes.md](02_Redes.md) | `network/` | Pendiente | Código listo, falta informe |
| 3 | Seguridad de la Información | [03_Seguridad.md](03_Seguridad.md) | `auth-service/`, `app-go/internal/auth/`, `network/` | Pendiente | Código listo, falta informe |
| 4 | Probabilidad y Estadística | [04_Estadistica.md](04_Estadistica.md) | `research/` | Pendiente | Análisis listo, falta informe y encuesta SUS |
| 5 | Tecnología y Sociedad | [05_Tecnologia_y_Sociedad.md](05_Tecnologia_y_Sociedad.md) | `research/instruments/`, `docs/` | Pendiente | Falta informe |

> Ajusten los nombres de las materias si en la malla tienen otro nombre oficial.

## Documentos comunes a todas las materias
| Documento | Ubicación |
|---|---|
| Descripción general, instalación rápida, créditos, licencia | [`README.md`](../README.md), [`LICENSE`](../LICENSE) |
| Manual de instalación (una máquina y dos sedes) | [`docs/MANUAL_INSTALACION.md`](../docs/MANUAL_INSTALACION.md) |
| Guion de la defensa (20 min) | [`docs/GUION_DEFENSA.md`](../docs/GUION_DEFENSA.md) |
| Acta de correcciones, autoevaluación y coevaluación | [`docs/ACTA_Y_EVALUACIONES.md`](../docs/ACTA_Y_EVALUACIONES.md) |
| Declaración de uso de IA | [`docs/DECLARACION_IA.md`](../docs/DECLARACION_IA.md) |
| Evidencias (capturas) | [`docs/evidencias/`](../docs/evidencias/) |
| Pruebas de integración y resultados | [`tests/`](../tests/) |
| Entregas de fases anteriores | [`docs/fases-anteriores/`](../docs/fases-anteriores/) |

## Pendientes del grupo
- [ ] Subir los informes finales de Redes, Seguridad, Estadística y Tecnología y Sociedad a `docs/informes/`
      (nombre sugerido: `Materia_Informe_Final.pdf`) y cambiar su estado en la tabla.
- [ ] Completar nombre del docente y fecha en la portada del informe de POO.
- [ ] Aplicar la encuesta SUS a usuarios reales y guardar `research/data/encuesta_sus.csv`.
- [ ] Repetir las mediciones de rendimiento entre sedes (hipótesis H4).
- [ ] Completar `docs/ACTA_Y_EVALUACIONES.md` después de la defensa.
- [ ] Agregar los enlaces a los videos de demostración, si la materia los pide.
