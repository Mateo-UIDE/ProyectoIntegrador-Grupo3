**Tabla 2. Tiempo de respuesta (ms) por operación y nivel de concurrencia**

| operacion        |   concurrencia |   n |   media |   mediana |   desv_est |     p95 |
|:-----------------|---------------:|----:|--------:|----------:|-----------:|--------:|
| Health (red)     |              1 | 200 |    0.17 |      0.16 |       0.08 |    0.28 |
| Health (red)     |              5 | 200 |    0.28 |      0.14 |       0.48 |    0.74 |
| Health (red)     |             10 | 200 |    0.26 |      0.14 |       0.53 |    0.56 |
| Health (red)     |             20 | 200 |    0.52 |      0.24 |       0.91 |    1.63 |
| Enviar mensaje   |              1 | 200 |    0.56 |      0.31 |       0.72 |    2.63 |
| Enviar mensaje   |              5 | 200 |    1.40 |      0.34 |       3.39 |    6.75 |
| Enviar mensaje   |             10 | 200 |    1.89 |      0.34 |       5.70 |    9.81 |
| Enviar mensaje   |             20 | 200 |    2.49 |      0.58 |       7.15 |   11.48 |
| Leer mensajes    |              1 | 200 |    0.34 |      0.30 |       0.27 |    0.43 |
| Leer mensajes    |              5 | 200 |    0.52 |      0.37 |       0.54 |    1.26 |
| Leer mensajes    |             10 | 200 |    0.70 |      0.35 |       0.88 |    2.60 |
| Leer mensajes    |             20 | 200 |    0.77 |      0.50 |       0.72 |    2.53 |
| Login (Argon2id) |              1 |  20 |   75.43 |     74.82 |       2.91 |   79.41 |
| Login (Argon2id) |              5 |  20 |  407.84 |    416.69 |      43.81 |  464.09 |
| Login (Argon2id) |             10 |  20 |  816.54 |    767.61 |     127.96 | 1023.92 |
| Login (Argon2id) |             20 |  20 | 1681.19 |   1778.10 |     218.58 | 1849.26 |
