#!/usr/bin/env python3
import os
from simple_salesforce import Salesforce
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Cargar variables de entorno
load_dotenv('.env.local')

# Obtener credenciales
username = os.getenv('SF_USERNAME')
password = os.getenv('SF_PASSWORD')
token = os.getenv('SF_TOKEN')
domain = os.getenv('SF_DOMAIN', 'login')

print(f"Conectando a Salesforce...")
print(f"Usuario: {username}")
print(f"Dominio: {domain}")

try:
    # Conectar a Salesforce
    sf = Salesforce(
        username=username,
        password=password,
        security_token=token,
        domain=domain
    )
    
    print("✅ Conexión exitosa!")
    print(f"Instance URL: {sf.base_url}")
    print(f"Session ID: {sf.session_id[:20]}...")
    
    # Intentar query de EventLogFile
    print("\nBuscando Event Log Files...")
    
    # Últimas 48 horas para asegurar que encontremos algo
    end_date = datetime.utcnow()
    start_date = end_date - timedelta(hours=48)
    
    query = f"""
        SELECT Id, EventType, LogDate, LogFileLength, CreatedDate
        FROM EventLogFile
        WHERE LogDate >= {start_date.strftime('%Y-%m-%dT%H:%M:%S.000+0000')}
        ORDER BY LogDate DESC
        LIMIT 10
    """
    
    result = sf.query(query)
    records = result.get('records', [])
    
    print(f"\n📊 Encontrados {len(records)} Event Log Files:")
    
    if records:
        for log in records[:5]:
            print(f"  - {log['EventType']}: {log['LogDate']} ({log.get('LogFileLength', 0)} bytes)")
    else:
        print("  ⚠️  No se encontraron Event Log Files en las últimas 48 horas")
        print("  Esto puede ser normal si:")
        print("  - Event Monitoring no está habilitado")
        print("  - Los logs se generan cada 24 horas (pueden tener retraso)")
        print("  - No hay actividad registrada")
        
        # Intentar una query más amplia
        print("\n  Buscando en los últimos 7 días...")
        query_7d = """
            SELECT Id, EventType, LogDate, LogFileLength
            FROM EventLogFile
            ORDER BY LogDate DESC
            LIMIT 5
        """
        result_7d = sf.query(query_7d)
        if result_7d.get('records'):
            print(f"  ✅ Encontrados {len(result_7d['records'])} logs en los últimos 7 días")
            for log in result_7d['records']:
                print(f"    - {log['EventType']}: {log['LogDate']}")
        else:
            print("  ❌ No se encontraron Event Log Files en absoluto")
            print("  Verifica que Event Monitoring esté habilitado en tu org")
    
except Exception as e:
    print(f"\n❌ Error conectando a Salesforce:")
    print(f"   {str(e)}")
    print("\nVerifica:")
    print("  1. Las credenciales en .env.local")
    print("  2. El security token es correcto")
    print("  3. El usuario tiene permisos de API")
    print("  4. Event Monitoring está habilitado")