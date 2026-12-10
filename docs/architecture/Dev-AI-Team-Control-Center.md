# Dev AI Team — Control Center

**Documento de arquitectura, evaluación técnica y handoff de implementación**  
**Fecha:** 2026-12-10 · **Versión:** 0.1 · **Estado:** propuesta aceptada conceptualmente; implementación pendiente de POC  
**Destinatario:** agente Claude responsable del repositorio existente de Dev AI Team.

> **Decisión:** adoptar Pixel Agents como candidato preferido para la capa visual, conservar OpenHands como core de ejecución y extender Dev AI Team con un centro de control multiproyecto. La adopción definitiva depende de la prueba de concepto y la revisión de licencias. No se propone reemplazar la arquitectura actual ni introducir una segunda plataforma de orquestación.

## 1. Contexto, problema y objetivo

Dev AI Team ya utiliza OpenHands como núcleo de agentes de desarrollo. El trabajo diario, sin embargo, también incluye sesiones independientes de Claude Code en VS Code o terminal, Codex, varios repositorios GitHub, issues, PR, pipelines y deployments. Hoy el operador debe alternar entre ventanas y herramientas para saber quién está trabajando, qué tarea está bloqueada y qué necesita una decisión humana.

El objetivo es construir una vista integrada que permita organizar ese trabajo, no solamente observar avatares animados. La visualización de oficina es un medio para entender rápidamente el estado del equipo. La información operativa debe sobrevivir a la terminación de las sesiones, al cierre del navegador y a los reinicios de los componentes.

### 1.1 Principios de diseño

- **Los proyectos y las tareas son persistentes; las sesiones son temporales.**
- OpenHands conserva su responsabilidad de ejecución. Control Center consume y coordina las capacidades que el core existente exponga.
- Debe ser posible observar una sesión iniciada fuera de Dev AI Team sin asumir que podemos controlarla.
- La oficina es una proyección de los datos operativos, no su fuente de verdad.
- Mantener un límite claro entre la lógica propia y el upstream de Pixel Agents.
- Priorizar una herramienta útil para el operador actual. La comercialización y el multiusuario avanzado no condicionan el MVP.
- Reutilizar servicios, contratos y convenciones existentes antes de crear nuevos componentes.

### 1.2 Alcance inicial y límites

| Dentro del MVP | Fuera del MVP |
|---|---|
| Oficina gráfica y estado de sesiones OpenHands y Claude Code externas | Sustituir OpenHands o implementar otro orquestador |
| Proyectos, repositorios, tareas, issues y PR relacionados | Marketplace, agentes autónomos nuevos, gamificación económica |
| Bandeja de intervención humana, inicialmente con enlaces a origen | Aprobar automáticamente permisos, merges o deployments |
| Despliegue web privado y persistencia de información operativa | SaaS público, facturación, multi-tenancy comercial |
| Reconexión, deduplicación, estados de desconexión y trazabilidad | Control universal de sesiones arbitrarias |

## 2. Alternativas de UI evaluadas

La comparación combina el análisis previo con una revisión de documentación pública del 10/12/2026. No es un benchmark de ejecución ni una auditoría de código completa. Las valoraciones son cualitativas; no utilizar números de estrellas como garantía de mantenimiento.

| Alternativa | Fortalezas | Limitaciones para Dev AI Team | Decisión |
|---|---|---|---|
| [Pixel Agents](https://github.com/pixel-agents-hq/pixel-agents) | UI pixel-art, motor Canvas 2D, editor, soporte web/VS Code, transporte y proveedores desacoplados; comunidad activa | Dominio centrado en sesiones; gestión de proyectos y GitHub propias; integración OpenHands pendiente | **Elegido para POC** |
| [Agent Office — arxdsilva](https://github.com/arxdsilva/agent-office) | Oficina 3D, memoria de proyectos, contexto, handoffs, arquitectura de puertos y adaptadores | Mayor solapamiento funcional con el core propio; menor certeza de continuidad y adaptación web | Alternativa de reserva; referencia para gestión de proyectos |
| [AgentOffice — esteban-dcp](https://github.com/esteban-dcp/AgentOffice) | Fork de Pixel Agents, integración MCP/GitHub CLI y aplicación Electron | Riesgo de heredar divergencias de otro fork; comprobar madurez y seguridad | Referencia para integraciones; no usar como upstream principal |
| [OpenHands Agent Canvas](https://github.com/OpenHands/OpenHands) | Interfaz técnica de conversaciones, conexión natural con Agent Server | No es una oficina pixel-art ni un centro operativo multiproyecto por sí solo | Complemento de ejecución y deep links |
| [Munder Difflin](https://github.com/CGuitar/munder-difflin) | Oficina 2D, múltiples CLI, terminales, memoria y comunicación | Orquestación propia que se superpone a Dev AI Team | Referencia visual y de adaptadores |
| [Pixel Office — basriayaz](https://github.com/basriayaz/pixel-office) | Roles, personalización, varios proveedores, integraciones y experiencia lúdica | Gestión de su propio equipo; gamificación y dominio poco alineados con el MVP | Referencia visual, no base |
| Agents Office (AJ Sahni) / Uncanny Office | Conceptos explorados en conversaciones anteriores | No se revalidó una licencia/base de código adecuada; no asumir derechos de integración | Excluidos hasta verificar identidad, código y licencia |

### 2.1 Por qué Pixel Agents

Se prioriza su estética, comunidad y separación técnica entre motor visual y ejecución. La arquitectura publicada presenta `core/` con contratos, `server/` con runtime y servidor, `adapters/vscode/` con integración de IDE y `webview-ui/` con UI web. El mismo runtime sirve a la extensión y al modo standalone. El transporte de mensajes puede funcionar con VS Code o WebSocket. El editor de oficinas y las áreas vinculadas a directorios permiten aprovechar el concepto de espacios por proyecto.

**Evidencia pública:** documentación de arquitectura [CLAUDE.md](https://github.com/pixel-agents-hq/pixel-agents/blob/main/CLAUDE.md), [CONTRIBUTING.md](https://github.com/pixel-agents-hq/pixel-agents/blob/main/CONTRIBUTING.md), [README](https://github.com/pixel-agents-hq/pixel-agents), [releases](https://github.com/pixel-agents-hq/pixel-agents/releases) y [package.json](https://github.com/pixel-agents-hq/pixel-agents/blob/main/package.json).

El código declara licencia MIT; **los recursos gráficos, tilesets, personajes, sonidos y marcas deben auditarse independientemente** antes de redistribuir o comercializar. No confundir código abierto con derechos ilimitados sobre assets. Verificar también las licencias de dependencias y conservar los avisos aplicables.

## 3. Diseño funcional del Control Center

### 3.1 Vistas principales

| Vista | Contenido y acciones |
|---|---|
| **Overview** | Agentes activos, proyectos activos, tareas bloqueadas, PR pendientes, fallos y bandeja de intervención. Puede integrarse como cabecera de Office en el MVP. |
| **Office** | Oficina pixel-art; áreas por proyecto; agentes administrados y externos; filtros; estados visibles; acceso al inspector. |
| **Projects** | Proyecto, repositorios, tareas/issues, branches/worktrees, sesiones vinculadas, PR, estado de CI/CD, actividad. No mostrar porcentajes de progreso inventados. |
| **GitHub** | Issues, PR, revisiones, checks, workflows y deployments asociados; enlaces al origen; filtros por proyecto y necesidades de intervención. |
| **Action Inbox** | Decisiones humanas pendientes y deduplicadas: permisos, planes, PR, deployment, incidentes y bloqueos; capacidad de actuar según permisos disponibles. |
| **Agent Inspector** | Panel contextual: proveedor, sesión, host, proyecto, tarea, última actividad, estado, capacidades, issue, branch, PR, enlace a sesión o terminal cuando exista. |

### 3.2 Wireframe conceptual

```text
┌─────────────────────────────────────────────────────────────────────┐
│ Dev AI Team — Control Center          Agentes | Proyectos | Inbox   │
├─────────────────────────────────────────────────────────────────────┤
│ Overview  |  Office  |  Projects  |  GitHub  |  Action Inbox        │
├──────────────────────────────────────────────┬──────────────────────┤
│ Proyecto: Todos     Estado: Todos            │ Agent Inspector      │
│                                              │                      │
│ ┌───────────────────┐ ┌───────────────────┐  │ Provider: OpenHands  │
│ │ DEV AI TEAM       │ │ FS.TAG            │  │ Project: Dev AI Team │
│ │ [Dev] [Tester]    │ │ [Claude] [Review] │  │ Issue: #42           │
│ │ coding / testing  │ │ waiting approval  │  │ Branch: feature/...  │
│ └───────────────────┘ └───────────────────┘  │ PR: #43              │
│ ┌───────────────────┐ ┌───────────────────┐  │ Last seen: ...       │
│ │ TRADA             │ │ INFRASTRUCTURE    │  │ [Open session]       │
│ │ [Codex]           │ │ [Claude CLI]      │  │ [Open issue]         │
│ └───────────────────┘ └───────────────────┘  │                      │
├──────────────────────────────────────────────┴──────────────────────┤
│ Action Inbox:  plan pendiente | review PR | deployment pendiente    │
└─────────────────────────────────────────────────────────────────────┘
```

Es un diseño ilustrativo; proyectos, agentes y números son ejemplos, no datos obtenidos de los repositorios reales. El estilo visual debe seguir el upstream, incluyendo accesibilidad, texto y símbolos además de color, y alternativa de lista para grandes cantidades de agentes.

### 3.3 Comportamiento de la oficina

- Agrupar por proyecto; opcionalmente filtrar por repositorio, rol, proveedor o estado.
- Usar áreas y asientos de Pixel Agents cuando sea viable. Mantener un `projectId` estable y separado del nombre del área y de la ruta local.
- Distinguir agentes gestionados, externos observables y subagentes. No inventar puestos, actividad ni jerarquías sin evidencia.
- Los estados operativos se traducen a animaciones existentes y, si hace falta, overlays propios (espera humana, offline, error).
- Un agente puede finalizar un turno y seguir vivo; una tarea puede continuar abierta con el agente desconectado.
- Al seleccionar una tarea o PR, abrir su detalle o enlace original; al seleccionar una sesión, mostrar sus relaciones y acciones disponibles.

## 4. Requerimientos

Prioridades: **P0** = indispensable para MVP; **P1** = siguiente incremento; **P2** = evolución. Los identificadores deben conservarse en issues, tests y PR.

### 4.1 Funcionales

| ID | Pri. | Requerimiento / aceptación |
|---|---|---|
| RF-01 | P0 | Mostrar sesiones OpenHands reales con identificador estable, proveedor, estado y última actividad. |
| RF-02 | P0 | Detectar al menos una sesión Claude Code iniciada independientemente en VS Code/terminal, con consentimiento y hooks o mecanismo documentado. |
| RF-03 | P0 | Normalizar eventos de proveedores a un contrato común, extensible sin modificar el dominio para cada CLI. |
| RF-04 | P0 | Registrar y consultar proyectos/repositorios persistentes, incluso sin agentes activos. |
| RF-05 | P0 | Asociar sesiones a proyecto por metadatos explícitos o repositorio/ruta; permitir asignación manual y mostrar desconocidos. |
| RF-06 | P0 | Renderizar estados y áreas de proyectos en oficina; ofrecer lista y filtros. |
| RF-07 | P0 | Inspector de sesión con origen, tarea y enlaces disponibles. |
| RF-08 | P0 | Distinguir actividad de sesión, estado de tarea y necesidad de intervención. |
| RF-09 | P0 | Visualizar issues, PR y checks de al menos un repositorio GitHub autorizado; enlaces al origen. |
| RF-10 | P0 | Action Inbox con pendientes de OpenHands, Claude y GitHub cuando exista señal verificable; deduplicación y resolución desde origen. |
| RF-11 | P0 | Recuperar snapshot coherente al reconectar; marcar stale/offline sin perder tareas. |
| RF-12 | P0 | Preservar layout y preferencias, independientes de la duración de la sesión. |
| RF-13 | P1 | Ampliar GitHub a workflows, deployments, revisiones y Projects v2 cuando sean útiles y estén autorizados. |
| RF-14 | P1 | Agregar collectors distribuidos para otras máquinas, servidores y contenedores. |
| RF-15 | P1 | Permitir comandos de agentes gestionados según capabilities reales: enviar mensaje, cancelar, reanudar, etc. |
| RF-16 | P1 | Resolver acciones humanas desde Control Center sólo con autorización, confirmación, revalidación y auditoría. |
| RF-17 | P1 | Historial de actividad y notificaciones selectivas; no alertar repetidamente por el mismo pendiente. |
| RF-18 | P1 | Mostrar tokens, costos o tiempos sólo si el proveedor entrega métricas fiables. |
| RF-19 | P2 | Incorporar Codex, Gemini CLI y otros proveedores mediante adaptadores. |
| RF-20 | P2 | Agentes y servicios operativos ajenos al desarrollo: scrapers, reportes, incidentes, runbooks. |
| RF-21 | P2 | Multiusuario/organizaciones, roles avanzados y segregación de datos, si se valida necesidad comercial. |

### 4.2 No funcionales

| ID | Pri. | Requerimiento |
|---|---|---|
| RNF-01 | P0 | Mantener OpenHands y la ejecución existente operativos si Control Center o Pixel Agents caen. |
| RNF-02 | P0 | Contratos versionados, eventos idempotentes, manejo de fuera de orden y reconexión con snapshot/reconciliación. |
| RNF-03 | P0 | Despliegue privado, autenticación, TLS en tránsito y credenciales fuera del repositorio. |
| RNF-04 | P0 | Mínimo privilegio: por defecto observación, no terminal remota ni aprobación implícita. |
| RNF-05 | P0 | No centralizar prompts, código fuente, transcripciones completas ni secretos por defecto; minimizar payload y retención. |
| RNF-06 | P0 | Cambios upstream pequeños, revisables, con pruebas y actualización reproducible; sin editar código generado a mano. |
| RNF-07 | P0 | Observabilidad: logs estructurados, métricas de lag, ingestión, duplicados, estado de adaptadores y errores. |
| RNF-08 | P0 | Manejar fallos de fuentes y red sin falsos estados de éxito. |
| RNF-09 | P0 | Revisar licencias del código, dependencias, assets y redistribución; mantener avisos y trazabilidad. |
| RNF-10 | P1 | Rendimiento: objetivo provisional p95 de propagación visual < 2 s en red local con 20 sesiones; validar bajo carga antes de comprometer SLO. |
| RNF-11 | P1 | Backups y migraciones compatibles; política de retención configurable, limpieza segura y exportación. |
| RNF-12 | P1 | Accesibilidad: navegación por teclado, estados textuales, alternativa no gráfica. |

## 5. Arquitectura propuesta

### 5.1 Decisiones y límites

Se recomienda una arquitectura de **capa operativa propia + proyección visual Pixel Agents**. El backend existente de Dev AI Team conserva proyectos, tareas, workflows y decisiones. Pixel Agents conserva layout, preferencias y representación de sesiones. No duplicar la autoridad de una misma entidad.

.NET, SignalR, SQL Server, RabbitMQ y Temporal son tecnologías alineadas con el stack habitual del propietario, **no una afirmación de que el repositorio actual de Dev AI Team las use todas**. Claude debe revisar la implementación actual y reutilizar su infraestructura. No introducir nuevas dependencias para cumplir literalmente este diagrama.

```mermaid
flowchart TB
    U[Operador] --> UI
    subgraph FE[Control Center Web]
        UI[Shell React / TypeScript]
        OF[Office / Pixel Agents UI]
        PJ[Projects]
        GH[GitHub]
        IB[Action Inbox]
        UI --> OF & PJ & GH & IB
    end
    OF <-->|WebSocket visual| PA[Pixel Agents runtime / Fastify]
    PJ & GH & IB <-->|API y realtime| API[Dev AI Team API existente + modulo Control Center]
    OF <-->|Metadatos operativos| API
    API --> DB[(Estado operativo persistente)]
    API --> CMD[Comandos y autorizacion]
    API --> EVT[Eventos / proyecciones existentes]
    EVT --> BR[Pixel Event Bridge]
    BR --> PA
    subgraph Integraciones
        OH[OpenHands / core existente]
        CC[Claude Code local / VS Code]
        CX[Otros agentes futuros]
        GIT[GitHub App / API]
    end
    OH --> AD[Agent Gateway / adaptadores]
    CC --> COL[Collector o hooks autorizados]
    CX --> COL
    COL --> AD
    AD --> EVT
    GIT --> GHA[GitHub Adapter]
    GHA --> EVT
    CMD -->|Solo capacidades autorizadas| OH
    CMD -->|Acciones autorizadas futuras| GIT
    CMD -.->|Solo si existe soporte real| COL
```

La conexión API/Office entrega metadata y selecciones; el WebSocket visual sólo maneja el estado de presentación. No conectar directamente el frontend a una cola, base de datos ni tokens de proveedores.

### 5.2 Componentes y responsabilidad

| Componente | Responsabilidad | Límite |
|---|---|---|
| Core existente | Ejecución y coordinación de agentes OpenHands; workflows actuales | No migrarlo al runtime visual |
| Control Center API | Proyectos, tareas, sesiones, read models, correlación, inbox, autorización | No implementar animaciones |
| Agent Gateway | Registro de proveedores, normalización y capacidades | No requerir que todo agente sea controlable |
| Agent Collector | Captura local o distribuida, heartbeat, buffering, autenticación de host | No exfiltrar transcripciones ni secretos |
| GitHub Adapter | Webhooks, lectura inicial, reconciliación de repositorios, issues y PR | GitHub mantiene autoridad de sus entidades |
| Pixel Event Bridge | Traducción de sesiones/eventos operativos a protocolo visual | No guardar decisiones de negocio |
| Pixel Agents | Motor gráfico, layout, estados visuales, transporte y runtime si se reutiliza | No ser base de datos de proyectos ni ejecutar OpenHands |
| Shell Web | Navegación y composición de Office, Projects, GitHub, Inbox e inspector | Mantener módulos propios fuera del upstream cuando sea posible |
| Persistencia/eventos | Estado y trazabilidad; usar mecanismos existentes | No crear bus adicional sin necesidad |

### 5.3 Propiedad de datos

| Entidad | Fuente de verdad |
|---|---|
| Proyecto, vínculo tarea-sesión, anotaciones e inbox local | Dev AI Team |
| Estado original de conversación/ejecución | OpenHands o proveedor externo; Dev AI Team mantiene proyección observada |
| Issue, PR, review, check, deployment | GitHub; proyección local reconciliable |
| Layout, sprites, asientos y preferencias visuales | Pixel Agents / almacenamiento visual propio |
| Decisiones, autorizaciones, acciones y auditoría propias | Dev AI Team |

## 6. Modelo operativo y contratos propuestos

Los siguientes nombres son conceptuales. Adaptarlos al lenguaje y contratos existentes del proyecto, sin generar entidades duplicadas.

| Entidad | Campos esenciales |
|---|---|
| Project | `projectId`, name, status, repositoryIds, metadata |
| Repository | `repositoryId`, provider, immutableExternalId, fullName, canonicalRemote |
| Host | `hostId`, label, environment, lastSeenAt, connectionStatus |
| AgentSession | `sessionId`, provider, externalSessionId, hostId, projectId?, taskId?, parentSessionId?, origin, capabilities, lastSeenAt |
| WorkItem | `taskId`, projectId, origin, externalRef?, lifecycleStatus, linkedSessions, linkedPRs |
| PullRequestRef | repositoryId, number, state, reviewStatus, checksStatus, URL |
| Intervention | `interventionId`, source, externalRef, projectId?, sessionId?, taskId?, type, state, createdAt, resolvedAt?, allowedActions |
| AgentEvent | eventId, schemaVersion, provider, hostId, externalSessionId, eventType, occurredAt, receivedAt, sourceCursor?, correlationId?, sanitizedPayload |

Identidad de sesión: clave externa con namespace de proveedor y host/instancia para evitar colisiones; mapear a identificador interno estable. Para OpenHands usar el identificador real de conversación y la instancia que lo emitió; para Claude, el identificador de sesión observado y el host. No confundir nombre de agente, ID visual, directorio o PID con identidad persistente.

### 6.1 Estados separados

- **Sesión:** `Starting`, `Running`, `Idle`, `WaitingForHuman`, `Error`, `Ended`, `Unknown`.
- **Actividad:** `Planning`, `Reading`, `Editing`, `Executing`, `Testing`, `Reviewing`, `Unknown`. Se infiere sólo cuando existan señales; nunca usarla como estado de cumplimiento.
- **Conectividad:** `Online`, `Stale`, `Offline`, `Unknown`. Un fallo de red no equivale a error del agente.
- **Tarea:** `Backlog`, `Ready`, `InProgress`, `Blocked`, `InReview`, `Done`, `Cancelled`, según el modelo existente.
- **Intervención:** `Open`, `Acknowledged`, `InProgress`, `Resolved`, `Expired`, `Cancelled`. Acknowledged no equivale a aprobación.

```mermaid
stateDiagram-v2
    [*] --> Starting
    Starting --> Running
    Starting --> Error
    Running --> Idle: termina turno
    Idle --> Running: nuevo turno
    Running --> WaitingForHuman: permiso o decision
    WaitingForHuman --> Running: decision confirmada
    WaitingForHuman --> Idle: solicitud cancelada
    Running --> Error: fallo verificado
    Error --> Running: recuperacion verificada
    Starting --> Ended
    Running --> Ended
    Idle --> Ended
    WaitingForHuman --> Ended
    Error --> Ended
    Ended --> [*]
```

`Unknown` y conectividad se gestionan como observación independiente. No cerrar una sesión sólo por falta de eventos; usar heartbeat, TTL calibrado y reconciliación con el proveedor.

### 6.2 Capacidades de agente

Ejemplo conceptual (no imponer C# si el core actual usa otro lenguaje):

```csharp
[Flags]
public enum AgentCapabilities
{
    None = 0,
    Observe = 1,
    AssignTask = 2,
    SendMessage = 4,
    Approve = 8,
    Pause = 16,
    Cancel = 32,
    Resume = 64,
    OpenSession = 128
}
```

Las capacidades dependen del proveedor, tipo de sesión, versión, permisos del operador y conexión. No habilitar botones sólo porque existe el flag: verificar autorización y estado en servidor. ACP (Agent Client Protocol) puede ser un adaptador futuro para sesiones iniciadas bajo un cliente compatible; **no asumir que ACP puede adoptar o controlar sesiones arbitrarias ya iniciadas**. MCP es integración de herramientas, no un protocolo universal de observación o control de sesiones.

### 6.3 Eventos y reconciliación

Contrato ilustrativo, no payload real de un proveedor:

```json
{
  "schemaVersion": 1,
  "eventId": "evt-unique-source-id",
  "provider": "openhands",
  "hostId": "worker-01",
  "externalSessionId": "conversation-abc",
  "eventType": "agent.activity.changed",
  "occurredAt": "2026-12-10T03:00:00Z",
  "receivedAt": "2026-12-10T03:00:01Z",
  "correlationId": "task-42",
  "payload": { "activity": "Editing", "projectId": "project-01" }
}
```

Proponer eventos `agent.session.started`, `agent.activity.changed`, `agent.permission.requested`, `agent.turn.completed`, `agent.session.ended`, `agent.heartbeat`, `intervention.opened`, `intervention.resolved`. Versionar y validar esquemas; conservar ID original o deducir hash de identidad estable de la entrega si no existe. Usar cursor/secuencia de origen cuando esté disponible; no imponer orden global por timestamp de equipos diferentes. Proyección idempotente, reintentos con backoff, snapshot al reconectar y política explícita de expiración. Si ya existe un bus/outbox, reutilizarlo; si no, empezar por persistencia transaccional y reconciliación antes de añadir infraestructura.

## 7. Integraciones y flujos

### 7.1 OpenHands — agente administrado

OpenHands Software Agent SDK y Agent Server documentan conversaciones y eventos HTTP/WebSocket. Inspeccionar la versión y el mecanismo exacto usado por Dev AI Team; podría utilizar una API o SDK diferente. No migrar de versión como parte de este trabajo salvo ADR independiente.

```mermaid
sequenceDiagram
    participant O as Operador / Dev AI Team
    participant H as OpenHands existente
    participant A as Adapter OpenHands
    participant D as Estado operativo
    participant B as Pixel Bridge
    participant P as Pixel Agents
    O->>H: Inicia tarea por flujo existente
    H-->>A: Eventos reales de conversacion
    A->>D: Normaliza y vincula sessionId / taskId
    D-->>B: Cambio de proyeccion confirmado
    B->>P: Evento visual compatible
    P-->>O: Avatar y actividad
    H-->>A: Solicitud de decision (si disponible)
    A->>D: Abrir intervencion idempotente
    D-->>O: Inbox pendiente
    O->>H: Decision mediante interfaz original (MVP)
    H-->>A: Estado confirmado por el proveedor
    A->>D: Resolver intervencion
    D-->>B: Actualizar estado
```

Mapeo tentativo: lectura/planificación → lectura o idle según evidencia; edición → animación de trabajo; comandos/tests → trabajo con label; solicitud humana → burbuja/overlay; final de turno → idle; fin de sesión confirmado → retirar avatar o mostrar historial. Validar los mensajes reales de Pixel Agents y no inventar nuevos estados de su protocolo.

### 7.2 Claude Code externo — observación independiente

Pixel Agents documenta detección local por hooks y fallback de transcripciones, incluyendo Watch All Sessions. Eso no equivale a detección distribuida ni garantiza todas las integraciones de Claude en VS Code. Probar explícitamente la extensión oficial y Claude Code ejecutado en terminal integrada por separado.

```mermaid
sequenceDiagram
    participant U as Desarrollador
    participant C as Claude Code en VS Code / terminal
    participant L as Collector local / hooks
    participant G as Agent Gateway
    participant D as Dev AI Team
    participant V as Office
    U->>C: Inicia sesion fuera de Dev AI Team
    C-->>L: SessionStart y eventos autorizados
    L->>G: Envio autenticado de metadata minima
    G->>D: Upsert de sesion y asociacion de proyecto
    D-->>V: Avatar externo y estado
    C-->>L: PermissionRequest / evento de espera
    L->>G: Evento de intervencion
    G->>D: Crear o actualizar Inbox
    U->>C: Responde en VS Code / terminal
    C-->>L: Evidencia posterior de resolucion o cierre
    L->>G: Actualizacion
    G->>D: Reconciliar pendiente
```

Eventos candidatos: `SessionStart`, `PreToolUse`, `PostToolUse`, `PermissionRequest`, `Stop`, `SessionEnd` y otros disponibles en la versión real. Un `Stop` no necesariamente significa fin de sesión; no resolver una solicitud sin señal suficiente. Los hooks deben preservar los hooks existentes, evitar bloquear el agente, enviar de manera asíncrona o mediante cola local cuando sea soportado y **no modificar el resultado de permisos**. Si no se dispone de eventos específicos, indicar limitación y ofrecer enlace/manual refresh. El collector debe deduplicar los eventos que ya emita Pixel Agents; evitar dos vías de alta para la misma sesión.

### 7.3 Asociación de sesión con proyecto

```mermaid
flowchart TD
    E[Sesion detectada] --> A{projectId confiable explicito?}
    A -->|Si| V[Validar pertenencia al proyecto]
    A -->|No| R{Repositorio remoto normalizado?}
    R -->|Si| M{Un solo proyecto coincide?}
    M -->|Si| V
    M -->|No| W[Buscar mapping host y ruta / worktree]
    R -->|No| W
    W --> K{Coincidencia inequivoca?}
    K -->|Si| V
    K -->|No| U[Unassigned / sugerir asignacion manual]
    V --> Q{Asignacion valida?}
    Q -->|Si| P[Persistir relacion y asignar area]
    Q -->|No| U
    U -->|Operador asigna| V
```

Normalizar remote SSH/HTTPS, usar ID de repositorio cuando se pueda y contemplar múltiples clones/worktrees, monorepos, forks y proyectos que comparten repositorio. Nunca elegir arbitrariamente ante ambigüedad. Registrar procedencia del vínculo: explícito, inferido o manual. Los metadatos explícitos sólo se aceptan de una fuente autorizada.

### 7.4 GitHub — issues, PR y CI/CD

Usar preferentemente la integración existente. Si no existe, crear GitHub App con acceso mínimo a repositorios seleccionados, inicialmente lectura; REST/GraphQL según necesidad. Webhooks: `issues`, `pull_request`, `pull_request_review`, `check_run`, `check_suite`, `workflow_run`, `deployment_status` y, si procede, `projects_v2_item`. Verificar disponibilidad y permisos efectivos por instalación y organización. Si la infraestructura local no es accesible para webhooks, comenzar con polling autenticado y cursor; no abrir servicios a Internet sin un diseño específico.

```mermaid
sequenceDiagram
    participant GH as GitHub
    participant A as GitHub Adapter
    participant D as Proyeccion operativa
    participant I as Action Inbox
    participant U as Operador
    A->>GH: Carga inicial y reconciliacion
    GH-->>A: Issues, PR, checks y revisiones
    A->>D: Upsert con IDs externos
    GH-->>A: Webhook o cambio detectado por polling
    A->>A: Verificar firma / entrega / permisos
    A->>D: Aplicar cambio idempotente
    D->>I: Evaluar reglas de intervencion
    I-->>U: PR necesita revision o decision
    U->>GH: Revisar en origen (MVP)
    GH-->>A: Actualizacion confirmada
    A->>D: Reconciliar
    D->>I: Resolver si corresponde
```

Relaciones explícitas desde el core, menciones de issues/PR y branch/commit son señales de correlación; branch por sí solo no prueba identidad. El estado `Ready to merge` debe considerar reglas de protección, reviews y checks, no solamente éxito de CI. Una solicitud de revisión debe referirse a una persona/equipo relevante o a una regla configurada; no abrir pendientes para cada PR del repositorio.

### 7.5 Ciclo de trabajo e intervención humana

```mermaid
flowchart LR
    IS[Issue / tarea] --> DEV[Agente Developer]
    DEV --> TEST[Tests / QA]
    TEST --> PR[Pull Request]
    PR --> CI[Checks y revision]
    CI --> OK{Requisitos satisfechos?}
    OK -->|No| FIX[Cambios o investigacion]
    FIX --> DEV
    OK -->|Si, requiere humano| IN[Action Inbox]
    IN --> DEC{Decision autorizada}
    DEC -->|Rechazo| FIX
    DEC -->|Aprobacion verificada| MERGE[Merge por flujo existente]
    OK -->|Si, no requiere humano| MERGE
    MERGE --> DEP[Deployment segun politica]
    DEP --> DONE[Tarea completada segun criterio]
```

Este flujo es ilustrativo, no una orden de automatizar merges o despliegues. En el MVP, Inbox sólo observa y redirige. En P1, cualquier acción remota debe revalidar estado y permisos, solicitar confirmación cuando corresponda, usar idempotency key, registrar actor/objetivo/resultado y reconciliar con la fuente. Si la sesión o PR cambió, marcar acción expirada y no ejecutar contra estado obsoleto.

### 7.6 Collectors distribuidos y resiliencia

```mermaid
flowchart TB
    subgraph Laptop[Equipo local]
        C[Claude / VS Code] --> L[Collector local]
        X[Codex futuro] --> L
    end
    subgraph Server[Servidor / Docker]
        O[OpenHands] --> A[Adapter del core]
    end
    subgraph Remote[Otro host futuro]
        R[Agente externo] --> K[Collector remoto]
    end
    L -->|TLS / identidad de host| G[Gateway autenticado]
    K -->|TLS / identidad de host| G
    A --> G
    G --> D[(Proyeccion operativa)]
    D --> B[Pixel Bridge]
    B --> W[Office web]
    D --> I[Projects / Inbox]
```

MVP: una máquina y un entorno OpenHands real. P1: heartbeat, credenciales rotables por host, buffering acotado, reintentos y estados offline. Mantener el servidor Pixel Agents y sus terminales en red privada; no compartir tokens de hook o abrir terminales remotas sin aislamiento. El navegador puede cerrarse sin afectar el procesamiento server-side; apagar el host local detiene sus agentes/collector, pero no debe borrar información persistida ni afectar agentes de otros hosts.

## 8. Evaluación técnica de Pixel Agents y decisiones pendientes

### 8.1 Puntos de extensión documentados

| Punto | Evidencia en upstream | Uso propuesto |
|---|---|---|
| `core/src/provider.ts` / `HookProvider` | Interfaz de normalización de hooks, instalación, herramientas y fallback opcional | Evaluar provider OpenHands; no simular instalación local si no corresponde |
| `server/src/providers/hook/<id>/` | Organización documentada de proveedores | Agregar módulo aislado y registro mínimo si el runtime lo permite |
| `server/src/agentRuntime.ts` | Runtime compartido entre standalone y VS Code | Reutilizar ciclo de vida visual, no ejecutar el core propio desde allí |
| `core/asyncapi.yaml` | Contrato de mensajes y tipos generados | Validar eventos con fixtures; no editar tipos generados manualmente |
| `webview-ui/src/transport/` | Abstracción de transporte para WebSocket y VS Code | Posible integración alternativa con un transporte propio |
| `webview-ui/` y motor de oficina | UI React y canvas; composición de pantalla, layout y assets | Reutilizar oficina y editor, añadir shell e inspector propios |
| Areas / Directories | Agrupación visual vinculada a directorios | Mapear áreas a proyectos y hosts mediante IDs propios |
| Watch All Sessions | Descubrimiento de sesiones externas locales | Validar Claude fuera de la extensión; no asumir descubrimiento entre hosts |

El documento upstream indica que Claude Code es el proveedor implementado actualmente. La extensión de un proveedor está prevista, pero `HookProvider` es una interfaz orientada a CLI/hooks; **no está demostrado que un servidor OpenHands remoto se adapte sin cambios adicionales**. Confirmar en el commit fijado la forma real de registrar agentes, manejar eventos remotos, correlacionar IDs y recuperar snapshots. No depender de métodos internos no estables sin encapsularlos.

### 8.2 Opciones de integración a comparar en el spike

| Opción | Enfoque | Ventaja | Riesgo |
|---|---|---|---|
| A. Runtime original + provider/bridge | Usar standalone y traducir eventos a través de un nuevo provider o ingreso soportado | Mayor reutilización del ciclo de vida y compatibilidad upstream | Supuestos de CLI local, identidad y persistencia visual; posible acoplamiento al runtime |
| B. Transporte visual propio | Mantener la oficina, implementar `MessageTransport` o servidor que respete el protocolo visual | Backend operativo como autoridad; evita forzar eventos remotos a hooks | Implementar handshake, snapshot, layouts, assets, estados y mensajes de vuelta; mayor riesgo de drift del protocolo |
| C. Standalone embebido temporalmente | UI original en ruta independiente o iframe privado, más shell propio | Cambios mínimos para validar utilidad y estilos | Selección, navegación y comunicación limitadas; no es arquitectura final por defecto |

**Preferencia inicial: A**, usando el servidor original y el mínimo bridge necesario. C es un fallback de POC. B merece un spike acotado si A exige tocar demasiado el runtime. Decidir tras comprobar los flujos reales. No mantener simultáneamente dos implementaciones de protocolo en producción.

```mermaid
flowchart TD
    S[Spike con commit fijo] --> A[Probar standalone y provider / bridge]
    A --> R{Sesion remota y snapshot funcionan con cambios acotados?}
    R -->|Si| Y[Elegir A y conservar runtime]
    R -->|No| B[Probar transporte visual alternativo]
    B --> F{Contrato completo y mantenimiento razonables?}
    F -->|Si| T[Elegir B y documentar contrato]
    F -->|No| C[Embedding temporal o alternativa Agent Office]
    Y --> ADR[Registrar ADR y PR plan]
    T --> ADR
    C --> ADR
```

### 8.3 Plan de prueba de concepto (Fase 0)

**Antes de escribir código**, Claude debe inspeccionar el repositorio Dev AI Team, sus instrucciones (`CLAUDE.md`, `AGENTS.md`, ADRs), dependencias y CI; identificar versión de OpenHands, puntos de emisión de eventos, modelo de proyectos, integración GitHub y persistencia. Presentar un mapa breve de componentes y gaps. Trabajar en una rama aislada; no cambiar producción ni refactorizar el core como parte de este spike.

1. **Baseline de Pixel Agents**. Clonar upstream, seleccionar tag o SHA conocido y registrar versión exacta, fecha, licencia y checksum de build cuando aplique. Instalar dependencias con lockfile. Probar standalone, UI simulada, editor, áreas, sesión Claude, permisos y reconnect. Ejecutar build, lint y tests del upstream.
2. **Integración visual mínima**. Montar el shell propio con cuatro rutas (Office, Projects, GitHub, Inbox), usando inicialmente datos de fixture identificados como tales. Probar la oficina como componente o ruta reutilizable, selección de agente y metadata externa.
3. **OpenHands real**. Conectar una conversación del core actual; observar inicio, actividad, idle, espera humana si se produce, cierre. No iniciar nuevos agentes desde Pixel Agents todavía. Probar duplicados y reconexión.
4. **Claude externo real**. Iniciar una sesión fuera del Control Center; probar VS Code y terminal. Vincular por proyecto, detectar una intervención real si existe, comprobar que no se autoaprueba nada. Verificar convivencia con hooks preexistentes y ausencia de duplicados.
5. **GitHub real y limitado**. Leer un repositorio autorizado, asociar un issue y un PR a la tarea/sesión, observar una revisión o check. No escribir en GitHub en el spike.
6. **Prueba de mantenimiento**. Integrar un commit upstream posterior o una versión de prueba en una rama separada. Medir conflictos, cambios de protocolo, assets y pruebas. No mergear si rompe invariantes.
7. **Decisión go/no-go**. Documentar resultados, capturas, evidencia de tests, diff frente al upstream, problemas de licencias y arquitectura elegida. Si falla un criterio esencial, recomendar fallback o modificación concreta.

Comandos de referencia, **a validar contra el SHA seleccionado** (Node requerido por upstream, actualmente documentado como >=20; preferir una versión LTS compatible):

```bash
# En un directorio de evaluación, no en el core existente
 git clone https://github.com/pixel-agents-hq/pixel-agents.git
 cd pixel-agents
 git checkout --detach <UPSTREAM_SHA_O_TAG_VERIFICADO>
 git rev-parse HEAD
 npm ci
 npm run build
 npm test
 # Confirmar script dev de webview-ui en package.json
 npm run dev -w webview-ui
```

La documentación también describe `npx pixel-agents` para standalone. Para pruebas reproducibles usar `npx pixel-agents@<VERSION_VERIFICADA>` en vez de ejecutar siempre latest, y revisar los hooks/permisos que instala antes de permitirlos. No pegar comandos con placeholders sin reemplazarlos.

### 8.4 Criterios de aceptación del POC

- [ ] Build y tests upstream pasan desde un checkout limpio; SHA, lockfile y runtime documentados.
- [ ] Se muestran al menos dos agentes reales: uno OpenHands y uno Claude iniciado fuera de la plataforma, sin duplicados.
- [ ] Se muestran al menos dos proyectos o áreas; la asignación y selección funcionan incluso tras reiniciar el navegador.
- [ ] Se prueba una transición de actividad real y una espera humana verificable; los eventos no aprobados no se ejecutan automáticamente.
- [ ] Se visualiza un issue y un PR reales, con enlace a origen y estado comprobado.
- [ ] El agente puede finalizar mientras la tarea y la intervención permanecen visibles si corresponde.
- [ ] Desconectar y reconectar el navegador no genera avatares fantasma ni borra tareas; pérdida de conectividad se distingue de fin de sesión.
- [ ] Detener Pixel Agents o el Control Center no interrumpe el flujo existente de OpenHands.
- [ ] La vista web funciona en entorno privado; terminales y endpoints sensibles no quedan expuestos.
- [ ] Se identifica y documenta el conjunto de archivos upstream modificados y se ejecuta una prueba de sincronización.
- [ ] Se completó la revisión inicial de licencias, incluida la de recursos gráficos; cualquier bloqueo de redistribución queda explícito.

Si algún criterio no puede comprobarse por falta de credenciales, permisos o entorno, registrar `Blocked` con la evidencia faltante; no declarar aprobado por simulación.

## 9. Fork, arquitectura de repositorios y mantenimiento

### 9.1 Estrategia recomendada

Mantener Dev AI Team como repositorio principal y un fork de Pixel Agents separado, consumido mediante SHA/versionado reproducible (por ejemplo, dependencia Git, submódulo o artefacto propio, según las convenciones del proyecto). **No copiar todo Pixel Agents dentro del repositorio como archivos propios sin historial.** No crear un monorepo nuevo ni dividir el core sin justificación.

Estructura lógica sugerida; los nombres no representan directorios ya existentes:

```text
DevAITeam/                          # Repositorio existente
├── docs/architecture/
│   ├── Dev-AI-Team-Control-Center.md
│   └── adr/
├── <backend-existente>/
│   ├── control-center/             # Proyectos, sesiones, inbox, read models
│   ├── integrations/openhands/     # Reutilizar adaptador actual si existe
│   ├── integrations/github/
│   └── integrations/agent-events/
├── <frontend-existente-o-nuevo>/
│   ├── shell/
│   ├── office/                     # Wrapper / facade visual
│   ├── projects/
│   ├── github/
│   ├── agents/
│   └── inbox/
├── collectors/                     # Sólo si se necesita componente local
├── tests/                          # Contratos, integraciones, E2E
└── deploy/                         # Seguir las convenciones existentes

pixel-agents-fork/                   # Repositorio separado, upstream preservado
├── core/                           # Original; cambios excepcionales
├── server/
│   └── src/providers/hook/          # Provider propio, si se elige A
├── adapters/vscode/                # Conservar original salvo necesidad real
├── webview-ui/                     # Export/composición mínima de oficina
├── tests/                          # Casos de regresión de extensiones
└── docs/                           # Registro del patch y compatibilidad
```

El wrapper y el bridge pertenecen a Dev AI Team siempre que sea viable. Si una parte necesita acceso al runtime interno, colocarla en el fork como patch pequeño y bien delimitado, con tests. No asumir que Pixel Agents publica un SDK React embebible o que el fork se puede consumir por import sin trabajo adicional; verificar exports, alias, assets y CSS durante el spike.

### 9.2 Ramas y sincronización

```mermaid
flowchart LR
    UP[Upstream main / release] --> BASE[SHA o release fijado]
    BASE --> MIR[Mirror upstream-main sin cambios propios]
    MIR --> SYNC[Rama sync temporal]
    PROD[Fork integration estable] --> SYNC
    SYNC --> CI[Build, tests, contratos, E2E y licencia]
    CI -->|Aprobado| PROD
    CI -->|Falla| FIX[Corregir patch minimo o posponer]
    FIX --> CI
    PROD --> TAG[Tag / SHA de fork aprobado]
    TAG --> PR[PR de actualizacion en Dev AI Team]
    PR --> APP[Despliegue versionado]
```

- `upstream-main`: espejo limpio, nunca agregar features propias.
- `main` o `integration`: rama estable del fork, protegida; sólo cambios revisados.
- `feature/...`: cambios pequeños e independientes (provider, export de Office, integración de selección).
- `sync/upstream-<tag-o-sha>`: rama temporal de sincronización; preferir merge para conservar historial compartido. Rebase sólo sobre ramas privadas no publicadas si el equipo lo prefiere.
- Versionar artefactos del fork, registrar su SHA upstream base y fijar el SHA del fork consumido por Dev AI Team. Nunca desplegar directamente `main` mutable.

Ejemplo de procedimiento (adaptar nombres y URLs al fork real; no ejecutarlo sin verificar):

```bash
 git remote add upstream https://github.com/pixel-agents-hq/pixel-agents.git
 git fetch upstream --tags
 # Crear o actualizar una rama espejo sin cambios propios mediante fast-forward
 git switch upstream-main
 git merge --ff-only upstream/main
 git switch integration
 git switch -c sync/upstream-<version>
 git merge --no-ff <sha-upstream-elegido>
 npm ci
 npm run build
 npm test
 # Ejecutar suite de contratos y E2E propia; abrir PR y revisar diff.
```

Si la rama espejo no existe, crearla desde `upstream/main` una sola vez. Si upstream reescribe historial, no forzar el push automáticamente: investigar y documentar. No automatizar el merge a producción; automatizar detección de releases y apertura de PR de actualización, con revisión humana.

### 9.3 Reglas para minimizar divergencia

| Mantener upstream | Extender en Dev AI Team | Patch permitido en fork |
|---|---|---|
| Motor Canvas, sprites, pathfinding, editor y mobiliario | Proyectos, issues, PR, inbox, permisos, historial | Export/facade de Office si es imprescindible |
| Contrato visual y generación de tipos | Eventos operativos y read models | Registro/adaptador de proveedor genérico |
| Runtime y hooks de Claude | Adaptadores de OpenHands y collector distribuido | Callback/metadata de selección no disponible |
| Configuración visual y persistencia de layout | Correlación de sesiones, tareas y repositorios | Pequeño mecanismo de extensión de transporte |

No editar el motor gráfico para implementar funcionalidades de negocio. No agregar campos arbitrarios al protocolo upstream: los mensajes tienen validación estricta; mantener metadata operativa en la API propia o proponer una extensión compatible y generar tipos desde AsyncAPI. No modificar archivos generados directamente. Mantener lista de patches con motivo, archivos, tests, estrategia de retiro y posible PR upstream. Considerar contribuir un provider OpenHands genérico, no la lógica propietaria de Dev AI Team.

### 9.4 Pipeline de calidad y actualización

Cada PR del fork debe pasar: lint, typecheck, build, tests originales y tests específicos. En Dev AI Team: contract tests con fixtures de Pixel Agents/OpenHands/Claude, pruebas E2E de arranque, selección, reconexión y estados, pruebas de idempotencia y seguridad. Verificar licencias y cambios de dependencias/assets antes de actualizar. Comparar diffs con `git diff <sha-base>...<sha-fork>` y guardar matriz de compatibilidad. Mantener versión anterior desplegable para rollback; si hay migración de layouts o datos, probar restauración y compatibilidad antes de promocionar. Evitar un fork que dependa de APIs internas sin pruebas de contrato.

## 10. Seguridad y observabilidad

- Autenticación y autorización centralizadas según infraestructura existente. Separar lectura y comandos; limitar por proyecto y host. MVP personal no equivale a acceso anónimo.
- GitHub App: permisos mínimos, repositorios explícitos, tokens de instalación de vida corta, validación de firma de webhook y deduplicación de delivery. No guardar PAT en frontend ni logs.
- Collectors: credencial de host con rotación, conexiones salientes TLS, límites de payload y tasa, buffering acotado. Validar identidad declarada contra identidad autenticada.
- Hooks: consentimiento, instalación y desinstalación reversibles, preservar configuración del usuario; no permitir bypass de permisos. Evitar ejecución arbitraria de shell por datos recibidos.
- Terminal y endpoints Pixel Agents: evaluar controles de acceso existentes. Deshabilitar/ocultar lanzamiento, cierre, terminal y bypass si el operador no está autorizado; **ocultar botones no sustituye validación server-side**. No exponer directamente Fastify a Internet.
- No almacenar transcripciones completas, comandos sensibles, contenido de archivos ni variables de entorno sin necesidad y consentimiento. Redactar secretos en logs. Definir retención de eventos y auditoría.
- Métricas sugeridas: `agent_events_received_total`, `agent_events_duplicate_total`, `agent_event_ingestion_lag_seconds`, `agent_adapter_connected`, `agent_sessions_stale`, `interventions_open`, `github_reconciliation_errors_total`, `pixel_bridge_errors_total`. Adaptar a naming y OpenTelemetry/Prometheus existentes; evitar labels de alta cardinalidad como sessionId.
- Alertar por fallos verificables y pendientes accionables. No confundir ausencia de actividad con fallo ni ausencia de resultados con incidente. Instrumentar health/readiness por componente y trazas con correlationId en logs.

## 11. Evolución: AI Operational Team

Control Center puede extenderse a actividades no relacionadas con software sin cambiar el motor visual ni reemplazar OpenHands. La evolución sería una generalización progresiva de agentes, tareas, intervenciones y recursos, no un producto nuevo construido de antemano.

| Desarrollo actual | Evolución operativa |
|---|---|
| Proyecto y repositorio | Proyecto, servicio, proceso o unidad operativa |
| Issue / PR | Solicitud, incidente, ejecución, reporte, ticket |
| Agente de programación | Agente de investigación, monitoreo, soporte o automatización |
| Checks CI/CD | Señales de health, SLO, workflow y resultado de proceso |
| Aprobación de merge | Aprobación de runbook o acción operativa |
| Áreas por proyecto | Áreas por equipo, proceso, servicio o entorno |

```mermaid
flowchart TB
    CC[Control Center / Oficina e Inbox] --> MODEL[Modelo comun de sesiones, trabajo e intervenciones]
    MODEL --> DEV[Dev AI Team]
    MODEL --> OPS[AI Operational Team]
    DEV --> OH[OpenHands]
    DEV --> GIT[GitHub y CI/CD]
    OPS --> MON[Prometheus / Grafana / alertas]
    OPS --> WF[Temporal u orquestador existente]
    OPS --> S[Scrapers, reportes y servicios]
    MON --> N[Eventos normalizados]
    WF --> N
    S --> N
    N --> MODEL
```

Ejemplo: un scraper corre correctamente y notifica cero resultados. Registrar éxito sin abrir alerta. Si falla su ejecución o incumple una condición de salud explícita, abrir una intervención deduplicada, asociarla a servicio y ejecución, mostrar un agente investigando si existe y enlazar a evidencia. Un runbook futuro puede pedir autorización antes de ejecutar acciones sensibles; las alertas no son permisos de ejecución.

### Criterios para considerar una bifurcación

- La herramienta demuestra utilidad diaria sin depender exclusivamente de agentes OpenHands.
- Existen al menos dos integraciones operativas reales con necesidad recurrente de supervisión humana.
- El modelo común se sostiene sin trasladar semántica GitHub a todos los procesos.
- Se identifica una necesidad comercial y de distribución distinta, con licencias aptas, antes de separar producto y roadmap.

Hasta entonces, mantenerlo como módulo **Dev AI Team — Control Center**. AI Operational Team / Dev Control son nombres de evolución potencial, no nuevas obligaciones del MVP.

## 12. Roadmap y backlog propuesto para Claude

Ordenar por dependencias, no por fechas arbitrarias. Las fases son incrementos verificables; no asumir estimaciones de la conversación anterior como compromiso sin revisar el código real.

| Fase | Entregable | Gate / dependencia |
|---|---|---|
| 0 — Descubrimiento y POC | Mapa del core, baseline Pixel Agents, comparación A/B, prueba mínima con agentes reales, ADR | Criterios de §8.4 y bloqueos explícitos |
| 1 — Integración base | Shell, Office, Agent Inspector, adaptador OpenHands, detección Claude, project mapping | No duplicar runtime; mantener compatibilidad upstream |
| 2 — Gestión de proyectos | Proyectos persistentes, issues/PR, GitHub, relaciones y filtros | Repositorio autorizado, lectura y reconciliación |
| 3 — Action Inbox | Intervenciones persistentes, deep links, notificaciones selectivas y estados verificables | No acciones remotas implícitas; deduplicación |
| 4 — Distribución y control | Collectors multi-host, capabilities reales, acciones remotas autorizadas y auditoría | Seguridad, pruebas de permisos y fallos |
| 5 — AI Operational Team | Integración de workflows operativos, alertas, servicios y runbooks | Validación de uso y ADR de generalización |

### 12.1 Issues iniciales sugeridos

| Issue | Objetivo | Depende de |
|---|---|---|
| CC-001 | Inventariar Dev AI Team y puntos de extensión; identificar componentes reutilizables | — |
| CC-002 | Fijar upstream Pixel Agents, correr baseline y revisar licencias | — |
| CC-003 | Spike de bridge/provider OpenHands y evaluación de transporte | CC-001, CC-002 |
| CC-004 | Spike de Claude externo y estrategia de identidad/consentimiento | CC-002 |
| CC-005 | Probar shell, áreas y selector de agente; definir fachada de Office | CC-002 |
| CC-006 | Validar repositorio GitHub, issue/PR y correlación | CC-001 |
| CC-007 | ADR de integración, fork y matriz de compatibilidad; prueba de sync | CC-003 a CC-006 |
| CC-008 | Implementar modelo operativo y reconciliación en backend existente | CC-007 |
| CC-009 | Implementar Office, Projects, GitHub e Inspector con datos reales | CC-008 |
| CC-010 | Implementar Action Inbox y cobertura E2E | CC-008, CC-009 |
| CC-011 | Documentar despliegue privado, observabilidad y rollback | CC-009, CC-010 |
| CC-012 | Evaluar collector distribuido y acciones remotas autorizadas | MVP validado |

El agente puede ajustar la división de issues tras el inventario. No crear automáticamente repositorios, issues, PR, credenciales ni deployments a partir de este documento sin que el operador haya autorizado las acciones correspondientes.

## 13. Handoff: instrucciones para Claude

### Prompt de arranque sugerido

> Leé `Dev-AI-Team-Control-Center.md` completo y las instrucciones vigentes del repositorio Dev AI Team. Sos el agente que ya mantiene este proyecto. Conservá OpenHands y la arquitectura actual; no introduzcas un orquestador nuevo ni refactorices módulos ajenos al objetivo. Primero realizá CC-001 a CC-007 en una rama de evaluación: inventariá el código, fijá un SHA de Pixel Agents, ejecutá el baseline, compará la integración por provider/bridge con la alternativa de transporte cuando sea necesario, y probá agentes OpenHands y Claude Code externos reales. Definí el mínimo conjunto de patches upstream y validá una actualización. Documentá resultados y bloqueos con evidencia, incluyendo tests, versiones, licencias y diagrama de la arquitectura real. Proponé un ADR y backlog ajustado. No hagas merge, deployment, cambios de credenciales, aprobación de permisos ni modificaciones a producción sin autorización. Si una capacidad no está disponible, documentala en vez de simularla como implementada. Después de aprobar la decisión técnica, implementá incrementos pequeños con pruebas de aceptación por requisito.

### Entregables esperados de la fase de evaluación

- `docs/architecture/control-center-discovery.md`: inventario real y diferencias con la propuesta.
- ADR de decisión: alternativa elegida, trade-offs, evidencia, límites, estrategia de rollback y criterios de reevaluación.
- Rama/PR del spike (no merge automático) y guía reproducible para ejecutar la demo.
- Matriz de compatibilidad: SHA upstream, SHA fork, versión Node, versión OpenHands, versión Claude, protocolo y pruebas.
- Checklist de criterios del POC con `Pass`, `Fail` o `Blocked` y evidencia.
- Listado de archivos modificados del upstream, motivos y registro de licencias.
- Backlog revisado y dependencias, con estimaciones sólo después del descubrimiento.

### Definition of Done para cada incremento

Código revisable, pruebas automatizadas y manuales relevantes, documentación actualizada, no regresiones en el core, sin secretos ni transcripciones sensibles, degradación segura ante desconexión, requisitos referenciados y cambios del fork justificados. La funcionalidad debe poder demostrarse con datos reales o fixtures claramente señalados; no mezclar ambos como si fueran producción.

## 14. Referencias y límites de verificación

Documentación pública consultada el 10/12/2026. Las ramas `main` son mutables: Claude debe fijar SHAs durante el POC y actualizar enlaces en el ADR a esos commits.

- Pixel Agents: [repositorio](https://github.com/pixel-agents-hq/pixel-agents), [arquitectura](https://github.com/pixel-agents-hq/pixel-agents/blob/main/CLAUDE.md), [contribución](https://github.com/pixel-agents-hq/pixel-agents/blob/main/CONTRIBUTING.md), [contrato AsyncAPI](https://github.com/pixel-agents-hq/pixel-agents/blob/main/core/asyncapi.yaml), [provider](https://github.com/pixel-agents-hq/pixel-agents/blob/main/core/src/provider.ts), [releases](https://github.com/pixel-agents-hq/pixel-agents/releases), [package.json](https://github.com/pixel-agents-hq/pixel-agents/blob/main/package.json).
- OpenHands: [Software Agent SDK](https://github.com/OpenHands/software-agent-sdk), [Agent Server](https://github.com/OpenHands/docs/blob/main/docs/sdk/arch/agent-server.mdx), [Agent Canvas / OpenHands](https://github.com/OpenHands/OpenHands).
- Claude Code: [referencia de hooks](https://code.claude.com/docs/en/hooks), [guía de hooks](https://claude.com/resources/articles/how-to-configure-hooks).
- GitHub: [eventos y payloads de webhooks](https://docs.github.com/en/webhooks/webhook-events-and-payloads), [GitHub Apps](https://docs.github.com/en/apps/creating-github-apps), [REST API](https://docs.github.com/en/rest), [GraphQL](https://docs.github.com/en/graphql).
- Alternativas: repositorios enlazados en §2.

**Límites y decisiones asumidas:** no se inspeccionó el repositorio privado de Dev AI Team ni se clonó, compiló o ejecutó Pixel Agents para este documento. Los nombres de módulos, contratos, wireframes, estados, SLO y diagramas son propuestas de diseño. La integración de OpenHands, el embebido de la oficina, la agrupación por proyecto, los hooks externos, los permisos de GitHub y las licencias de assets requieren validación empírica. Se eligió observación antes que control remoto, fork separado y un MVP privado para reducir riesgo; Claude debe contrastar estas decisiones con las convenciones existentes y registrar cualquier cambio. No se garantiza que el upstream ofrezca un SDK de plugins o compatibilidad estable para todos los puntos internos.

---

**Resultado esperado:** una consola diaria útil, con Pixel Agents como representación visual reutilizable, OpenHands como motor de ejecución, Dev AI Team como autoridad operativa y un camino gradual hacia AI Operational Team sin comprometer el mantenimiento ni duplicar capacidades.
