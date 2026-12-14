# 1. Programación Orientada a Objetos

**Qué se evalúa:** aplicación cliente-servidor en Go, aplicación de POO en Go, organización modular e
integración con el servicio de autenticación en FastAPI.

## Dónde está cada cosa
| Requisito de la guía | Ubicación |
|---|---|
| Cliente en Go | `app-go/cmd/client/` (consola y modo de medición `-bench`) y `app-go/web/static/` (cliente web) |
| Servidor en Go | `app-go/cmd/server/`, `app-go/internal/httpapi/` |
| Entidades (structs) y reglas | `app-go/internal/domain/` (Usuario, Mensaje, Canal) |
| Interfaces y polimorfismo | `storage.Store` (Memoria, Archivo), `auth.Autenticador`, `auth.Directorio` |
| Composición | `storage.Archivo` embebe `*storage.Memoria` |
| Manejo de errores con `error` | errores centinela en `domain` y `auth`, `ErrHTTP` en el cliente |
| Módulo y paquetes | `app-go/go.mod` (módulo `chatcorp`), carpeta `internal/` |
| Integración con FastAPI | `app-go/internal/auth/`, `auth-service/` |
| Pruebas unitarias | `*_test.go` (32 casos): `cd app-go && go test -race ./...` |
| Diagrama de paquetes | `docs/diagramas/paquetes_go.png` |

## Informe
[`docs/informes/POO_Informe_Tecnico_Final.pdf`](../docs/informes/POO_Informe_Tecnico_Final.pdf)

## Fases anteriores
- Entrega 1: `docs/fases-anteriores/poo/entrega1/Etapa1.pdf`
- Entrega 2 (prototipo TCP, semana 10): `docs/fases-anteriores/poo/entrega2-prototipo-tcp/`

## Demostración rápida
```bash
python scripts/iniciar.py                       # levanta FastAPI y el servidor Go
cd app-go && go run ./cmd/client -server https://localhost:9443 -ca ../certs/ca.crt -u <usuario>
```
