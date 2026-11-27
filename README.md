# ExpenseTracker Agent

Agente de control de gastos construido con AWS AgentCore y Strands SDK. Permite registrar gastos, consultar presupuestos y analizar patrones de gasto en lenguaje natural.

## Herramientas disponibles

| Tool | Descripción |
|---|---|
| `add_expense` | Registra un nuevo gasto |
| `get_expenses` | Lista gastos, con filtro opcional por categoría |
| `budget_status` | Muestra gastado vs presupuesto por categoría |
| `get_spending_summary` | Distribución porcentual del gasto total |

Categorías válidas: `food`, `transport`, `entertainment`, `health`, `shopping`, `utilities`, `other`.

## Estructura del proyecto

```
ExpenseTracker/
├── agentcore/
│   ├── agentcore.json        # Configuración del runtime, memoria y gateway
│   ├── aws-targets.json      # Cuenta y región AWS
│   ├── .env.local            # Variables locales (gitignoreado)
│   └── cdk/                  # Stack CDK para deploy
├── app/ExpenseTracker/
│   ├── main.py               # Entrypoint con tools y lógica del agente
│   ├── pyproject.toml        # Dependencias
│   ├── model/                # Carga del modelo Bedrock
│   ├── memory/               # Configuración de memoria por sesión
│   └── mcp_client/           # Cliente MCP para gateway externo (opcional)
├── chat.py                   # Cliente de chat interactivo para pruebas locales
├── sse.jq                    # Filtro jq para leer respuestas SSE con curl
└── README.md
```

## Ejecución local

### 1. Instalar dependencias

```bash
cd app/ExpenseTracker
uv sync
```

### 2. Levantar el servidor de desarrollo

```bash
cd agentcore
agentcore dev
```

El servidor queda corriendo en `http://localhost:8082`. Déjalo en esta terminal.

### 3. Chatear con el agente

En otra terminal, desde la raíz del proyecto:

```bash
python3 chat.py
```

Para retomar una sesión anterior:

```bash
python3 chat.py --session nombre-sesion
```

### Alternativa: curl directo

Si prefieres invocar manualmente con curl, usa el token de prueba local y el filtro `sse.jq` para leer la respuesta:

```bash
TOKEN="eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0.eyJzdWIiOiJ1c2VyLXRlc3QtMTIzIn0."

curl -s -X POST http://localhost:8082/invocations \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -H "X-Amzn-Bedrock-AgentCore-Runtime-Session-Id: session-001" \
  -d '{"prompt": "cómo está mi presupuesto?"}' \
  | jq -rj --raw-input -f sse.jq
```

## Deploy a AWS

Cuando el agente esté listo para producción:

```bash
cd agentcore
agentcore deploy
```

Una vez deployado, invócalo sin `--local`:

```bash
agentcore invoke --runtime ExpenseTracker --payload '{"prompt": "cómo está mi presupuesto?"}'
```

## Gateway MCP (opcional)

Para conectar herramientas externas (ej. web search), configura un gateway:

```bash
agentcore add gateway
```

El CLI inyecta la URL automáticamente como `AGENTCORE_GATEWAY_EXPENSETRACKER_URL`. Para pruebas locales, agrégala en `agentcore/.env.local`.
