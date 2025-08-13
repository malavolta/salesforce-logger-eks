# 🔐 Configuración de Salesforce para Recolección de Logs

## Prerequisitos

1. **Permisos necesarios en Salesforce:**
   - API Enabled
   - View Event Log Files
   - View All Data (recomendado)

2. **Licencia requerida:**
   - Salesforce Shield Event Monitoring ADD-ON
   - O Salesforce Event Monitoring (standalone)

## Opción 1: Autenticación con Usuario y Password

### 1. Obtener tu Security Token

1. Ve a **Setup** → **My Personal Information** → **Reset My Security Token**
2. Salesforce enviará el token a tu email
3. Guarda este token de forma segura

### 2. Configurar las credenciales

Edita el archivo `.env.local`:

```bash
TEST_MODE=false
SF_USERNAME=tu_email@empresa.com
SF_PASSWORD=tu_password_sin_token
SF_TOKEN=tu_security_token_aqui
SF_DOMAIN=login  # Usar 'test' para sandbox
```

**Nota:** La contraseña y el token van separados. El sistema los concatenará automáticamente.

## Opción 2: Autenticación OAuth (Recomendado para Producción)

### 1. Crear una Connected App en Salesforce

1. Ve a **Setup** → **Apps** → **App Manager**
2. Click en **New Connected App**
3. Configura:
   - **Connected App Name**: Salesforce Logs Collector
   - **API Name**: Salesforce_Logs_Collector
   - **Contact Email**: tu_email@empresa.com
   - **Enable OAuth Settings**: ✓
   - **Callback URL**: http://localhost:8000/callback
   - **Selected OAuth Scopes**:
     - Access and manage your data (api)
     - Perform requests on your behalf at any time (refresh_token, offline_access)
     - Access your basic information (id, profile, email, address, phone)
   - **Require Secret for Web Server Flow**: ✓

4. Click **Save** y luego **Continue**
5. Anota el **Consumer Key** y **Consumer Secret**

### 2. Configurar OAuth en el proyecto

```bash
# En .env.local
TEST_MODE=false
SALESFORCE_CLIENT_ID=tu_consumer_key_aqui
SALESFORCE_CLIENT_SECRET=tu_consumer_secret_aqui
SALESFORCE_USERNAME=tu_email@empresa.com
SALESFORCE_PASSWORD=tu_password
SALESFORCE_INSTANCE_URL=https://tu_dominio.my.salesforce.com
```

## Verificar acceso a Event Log Files

### 1. Prueba manual en Salesforce

Ejecuta esta query en **Developer Console** o **Workbench**:

```sql
SELECT Id, EventType, LogDate, LogFile 
FROM EventLogFile 
WHERE LogDate = TODAY 
LIMIT 10
```

Si obtienes resultados, tu organización tiene Event Monitoring habilitado.

### 2. Verificar permisos del usuario

```sql
SELECT Id, Name, PermissionsViewEventLogFiles, PermissionsApiEnabled 
FROM Profile 
WHERE Id IN (SELECT ProfileId FROM User WHERE Username = 'tu_usuario@empresa.com')
```

## Tipos de Event Logs disponibles

Los siguientes tipos de eventos están disponibles en Salesforce:

- **API**: Llamadas SOAP API
- **RestApi**: Llamadas REST API (incluye APIs custom)
- **BulkApi**: Operaciones bulk
- **Login/Logout**: Eventos de autenticación
- **ApexExecution**: Ejecución de código Apex
- **ApexTrigger**: Disparadores de Apex
- **Report**: Ejecución de reportes
- **Dashboard**: Acceso a dashboards
- **VisualforceRequest**: Páginas Visualforce
- **LightningPageView**: Páginas Lightning
- **FlowExecution**: Ejecución de flujos
- **URI**: Acceso a URIs
- Y muchos más...

## Configuración del Collector

### 1. Actualiza .env.local con tus credenciales

### 2. Reinicia el collector:

```bash
# Detener el collector actual
Ctrl+C

# Reiniciar con nuevas credenciales
./run_local.sh
```

### 3. Verificar conexión:

```bash
# El health check debería mostrar test_mode: false
curl http://localhost:18000/health

# Forzar una recolección manual
curl -X POST http://localhost:18000/collect
```

### 4. Verificar logs recolectados:

```sql
-- En PostgreSQL
SELECT event_type, COUNT(*) 
FROM event_logs 
WHERE data->>'TestData' IS NULL  -- Solo logs reales
GROUP BY event_type 
ORDER BY COUNT(*) DESC;
```

## Troubleshooting

### Error: "INVALID_LOGIN"
- Verifica que el token de seguridad sea correcto
- Para sandbox, usa `SF_DOMAIN=test`
- Asegúrate de que el usuario tenga API enabled

### Error: "INSUFFICIENT_ACCESS"
- El usuario necesita el permiso "View Event Log Files"
- Contacta a tu administrador de Salesforce

### Error: "REQUEST_LIMIT_EXCEEDED"
- Has alcanzado el límite de API calls
- Ajusta `COLLECTION_INTERVAL` a un valor mayor (ej: 600 para 10 minutos)

### No se recolectan logs
- Los Event Log Files se generan cada 24 horas (hourly con licencia adicional)
- Pueden tener un retraso de hasta 3 horas
- Verifica que tu organización tenga Event Monitoring habilitado

## Mejores Prácticas

1. **Usa una cuenta de servicio dedicada** en lugar de tu usuario personal
2. **Configura IP Whitelisting** en Salesforce para mayor seguridad
3. **Monitorea el uso de API** para no exceder límites
4. **Usa OAuth** para producción en lugar de usuario/password
5. **Rota las credenciales** regularmente
6. **Nunca commits credenciales** al repositorio

## Límites de API

- **Enterprise Edition**: 1,000 calls per user per 24 hours
- **Unlimited Edition**: 5,000 calls per user per 24 hours
- **Performance Edition**: 10,000 calls per user per 24 hours

Ajusta `COLLECTION_INTERVAL` según tus límites:
- Cada recolección usa ~2-5 API calls
- Con intervalo de 5 minutos = ~576-1440 calls/día
- Con intervalo de 30 minutos = ~96-240 calls/día