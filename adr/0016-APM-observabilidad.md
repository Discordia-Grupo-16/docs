# ADR-0016: Observabilidad en ECS

- **Estado:** Aceptado
- **Fecha:** 2026-12-04
- **Decisores:** Equipo de Infraestructura
- **Servicios afectados:** Todos los servicios desplegados en ECS

## Contexto

Los servicios se despliegan en ECS/Fargate y necesitan métricas operativas y registros centralizados sin agregar componentes adicionales de observabilidad ni instrumentación APM.

## Decisión

- Utilizar las **métricas nativas de ECS** en CloudWatch para observar el estado de los servicios y tareas, como CPU, memoria y ejecución de los contenedores.
- Configurar el log driver de los contenedores para enviar sus logs a **CloudWatch Logs**.
- Configurar una retención compatible con los requisitos operativos y controlar el volumen de logs para administrar costos.
- No incluir tokens, credenciales, payloads, contenido de mensajes ni datos personales en los logs.

## Consecuencias

**Positivas**

- Observabilidad basada exclusivamente en servicios gestionados por AWS y con menor complejidad operativa.
- Los equipos pueden consultar métricas de ECS y logs de contenedor desde CloudWatch.
- No se agregan sidecars, agentes ni cambios de instrumentación a las aplicaciones.

**Costos y limitaciones**

- CloudWatch cobra por ingesta y retención de logs y por las métricas utilizadas.
- Las métricas de ECS no reemplazan el seguimiento de transacciones ni el diagnóstico de trazas entre servicios.
- El análisis de fallos se realizará a partir de métricas de ECS y logs de contenedor, sin trazabilidad distribuida.

## Referencias

- [Convenciones de observabilidad](../procesos/convenciones.md#observabilidad-y-trazabilidad)
- [Catálogo y propagación de eventos](../arquitectura/eventos.md)
- [Infraestructura Terraform en AWS](../infra/terraform/README.md)
