#!/usr/bin/env python3
"""
Descarga Event Log Files usando el servlet FileDownload de Salesforce
Basado en la documentación oficial: /servlet/servlet.FileDownload?file=<ELF_ID>
"""

import os
import sys
import csv
import io
import gzip
import base64
import requests
from datetime import datetime, timedelta
from dotenv import load_dotenv
from simple_salesforce import Salesforce
import pandas as pd

# Load environment
load_dotenv('.env.local')

def connect_salesforce():
    """Conectar a Salesforce"""
    print("🔐 Conectando a Salesforce...")
    sf = Salesforce(
        username=os.getenv('SF_USERNAME'),
        password=os.getenv('SF_PASSWORD'),
        security_token=os.getenv('SF_TOKEN'),
        domain=os.getenv('SF_DOMAIN', 'login')
    )
    print(f"✅ Conectado a: {sf.sf_instance}")
    print(f"   Session ID: {sf.session_id[:20]}...")
    return sf

def download_via_servlet(sf, elf_id):
    """
    Descarga el Event Log File usando el servlet FileDownload
    URL formato: https://instance.salesforce.com/servlet/servlet.FileDownload?file=<ELF_ID>
    """
    try:
        # Construir URL del servlet
        servlet_url = f"https://{sf.sf_instance}/servlet/servlet.FileDownload?file={elf_id}"
        print(f"  📥 Descargando vía servlet: {servlet_url}")
        
        # Headers con la sesión de Salesforce
        headers = {
            'Authorization': f'Bearer {sf.session_id}',
            'Cookie': f'sid={sf.session_id}',
            'Accept': 'text/csv, application/octet-stream, */*'
        }
        
        # Hacer la petición
        response = requests.get(servlet_url, headers=headers, allow_redirects=True)
        
        print(f"  📊 Status Code: {response.status_code}")
        print(f"  📊 Content Type: {response.headers.get('Content-Type', 'Unknown')}")
        print(f"  📊 Content Length: {len(response.content)} bytes")
        
        if response.status_code == 200:
            return response.content
        else:
            print(f"  ❌ Error {response.status_code}: {response.text[:200]}")
            return None
            
    except Exception as e:
        print(f"  ❌ Error descargando: {str(e)}")
        return None

def download_via_rest_api(sf, log_file_path):
    """
    Método alternativo: Descarga usando REST API con el campo LogFile
    """
    try:
        print(f"  📥 Descargando vía REST API: {log_file_path}")
        
        # Hacer GET request al LogFile endpoint
        full_url = f"https://{sf.sf_instance}{log_file_path}"
        headers = {
            'Authorization': f'Bearer {sf.session_id}',
            'Accept': 'application/octet-stream, text/csv, */*'
        }
        
        response = requests.get(full_url, headers=headers)
        
        if response.status_code == 200:
            return response.content
        else:
            print(f"  ❌ REST API Error {response.status_code}")
            return None
            
    except Exception as e:
        print(f"  ❌ Error REST API: {str(e)}")
        return None

def process_content(content):
    """
    Procesa el contenido descargado (puede estar comprimido o codificado)
    """
    if not content:
        return None
    
    try:
        # Verificar si es GZIP
        if content[:2] == b'\x1f\x8b':
            print("  📦 Formato GZIP detectado, descomprimiendo...")
            content = gzip.decompress(content)
        
        # Intentar decodificar como texto
        encodings = ['utf-8', 'utf-16', 'utf-16-le', 'latin-1', 'iso-8859-1']
        
        for encoding in encodings:
            try:
                text_content = content.decode(encoding)
                print(f"  ✅ Decodificado con {encoding}")
                
                # Verificar si es CSV válido
                if '\n' in text_content and (',' in text_content or '\t' in text_content):
                    return text_content
                    
            except UnicodeDecodeError:
                continue
        
        # Si no es texto, podría ser binario o BASE64
        try:
            # Intentar decodificar BASE64
            decoded = base64.b64decode(content)
            if decoded[:2] == b'\x1f\x8b':
                decoded = gzip.decompress(decoded)
            return decoded.decode('utf-8')
        except:
            pass
        
        # Último intento: forzar decodificación
        return content.decode('utf-8', errors='ignore')
        
    except Exception as e:
        print(f"  ❌ Error procesando contenido: {str(e)}")
        # Mostrar primeros bytes para debug
        print(f"  🔍 Primeros 50 bytes: {content[:50]}")
        return None

def parse_csv_content(csv_content):
    """Parsea el contenido CSV"""
    try:
        # Intentar como CSV
        df = pd.read_csv(io.StringIO(csv_content))
        return df
    except:
        try:
            # Intentar como TSV
            df = pd.read_csv(io.StringIO(csv_content), sep='\t')
            return df
        except Exception as e:
            print(f"  ❌ Error parseando: {str(e)}")
            # Mostrar primeras líneas para debug
            lines = csv_content.split('\n')[:5]
            print("  🔍 Primeras líneas del archivo:")
            for i, line in enumerate(lines, 1):
                print(f"     {i}: {line[:100]}")
            return None

def analyze_and_display(df, event_type):
    """Analiza y muestra los datos del Event Log"""
    print(f"\n  📊 ANÁLISIS DE {event_type}:")
    print("  " + "="*60)
    
    print(f"  Total de registros: {len(df)}")
    print(f"  Total de columnas: {len(df.columns)}")
    
    # Mostrar columnas disponibles
    print("\n  📋 Columnas disponibles:")
    for i, col in enumerate(df.columns[:20], 1):
        print(f"    {i:2}. {col}")
    
    if event_type == 'RestApi' and 'URI' in df.columns:
        print("\n  🔝 TOP 10 ENDPOINTS:")
        uri_counts = df['URI'].value_counts().head(10)
        for uri, count in uri_counts.items():
            print(f"    {count:4}x → {uri}")
        
        # Mostrar llamadas de ejemplo
        if all(col in df.columns for col in ['URI', 'METHOD', 'USER_NAME']):
            print("\n  📝 EJEMPLOS DE LLAMADAS:")
            sample = df[['URI', 'METHOD', 'USER_NAME', 'STATUS_CODE'] 
                       if 'STATUS_CODE' in df.columns 
                       else ['URI', 'METHOD', 'USER_NAME']].head(5)
            
            for idx, row in sample.iterrows():
                print(f"\n    Llamada #{idx + 1}:")
                for col, value in row.items():
                    print(f"      {col}: {value}")

def main():
    print("="*70)
    print(" DESCARGA DE EVENT LOG FILES VÍA SERVLET")
    print("="*70 + "\n")
    
    sf = connect_salesforce()
    
    # Query Event Log Files
    print("\n🔍 Buscando Event Log Files...")
    
    # Buscar logs del 12 de agosto o los más recientes disponibles
    query = """
        SELECT Id, EventType, LogDate, LogFileLength, LogFile, 
               CreatedDate, Interval, Sequence
        FROM EventLogFile
        WHERE EventType IN ('RestApi', 'API', 'ApexCallout', 'MetadataApiOperation', 'Login', 'AuraRequest')
        AND LogDate >= 2025-08-12T00:00:00.000Z
        ORDER BY LogDate DESC
        LIMIT 10
    """
    
    try:
        result = sf.query(query)
        logs = result.get('records', [])
        
        print(f"✅ Encontrados {len(logs)} archivos de log\n")
        
        if not logs:
            # Buscar cualquier log reciente
            query_any = """
                SELECT Id, EventType, LogDate, LogFileLength 
                FROM EventLogFile 
                WHERE LogDate >= LAST_N_DAYS:2
                ORDER BY LogDate DESC 
                LIMIT 10
            """
            result_any = sf.query(query_any)
            
            if result_any.get('records'):
                print("📋 Logs disponibles (últimos 2 días):")
                for log in result_any['records']:
                    print(f"  - {log['EventType']}: {log['LogDate']} (ID: {log['Id']})")
                    
                print("\n💡 Intenta con estos IDs usando el servlet:")
                print(f"   https://{sf.sf_instance}/servlet/servlet.FileDownload?file=<ID>")
            else:
                print("❌ No hay Event Log Files disponibles")
            return
        
        success_count = 0
        
        # Procesar cada log
        for log in logs:
            print(f"\n{'='*70}")
            print(f" {log['EventType']} - {log['LogDate']}")
            print(f"{'='*70}")
            print(f"  ID: {log['Id']}")
            print(f"  Tamaño: {log.get('LogFileLength', 0):,} bytes")
            
            # Método 1: Servlet FileDownload
            print("\n  🔄 Método 1: Servlet FileDownload")
            content = download_via_servlet(sf, log['Id'])
            
            # Si falla, intentar método REST API
            if not content and log.get('LogFile'):
                print("\n  🔄 Método 2: REST API")
                content = download_via_rest_api(sf, log['LogFile'])
            
            if content:
                print("  ✅ Contenido descargado")
                
                # Procesar contenido
                csv_content = process_content(content)
                
                if csv_content:
                    # Parsear CSV
                    df = parse_csv_content(csv_content)
                    
                    if df is not None and not df.empty:
                        success_count += 1
                        
                        # Analizar
                        analyze_and_display(df, log['EventType'])
                        
                        # Guardar
                        filename = f"{log['EventType']}_{log['Id']}.csv"
                        df.to_csv(filename, index=False)
                        print(f"\n  💾 Guardado en: {filename}")
                        print(f"     ({len(df)} registros, {len(df.columns)} columnas)")
                    else:
                        print("  ⚠️  No se pudo parsear como CSV")
                        
                        # Guardar contenido raw para análisis
                        raw_filename = f"{log['EventType']}_{log['Id']}_raw.txt"
                        with open(raw_filename, 'wb') as f:
                            f.write(content)
                        print(f"  💾 Contenido raw guardado en: {raw_filename}")
                else:
                    print("  ⚠️  No se pudo procesar el contenido")
            else:
                print("  ❌ No se pudo descargar")
                
                # Proporcionar URL manual
                print(f"\n  💡 Intenta descargar manualmente:")
                print(f"     1. Via navegador (con sesión activa):")
                print(f"        https://{sf.sf_instance}/servlet/servlet.FileDownload?file={log['Id']}")
                print(f"     2. Via ELF Browser en Setup:")
                print(f"        Setup → Event Monitoring → Event Log File Browser")
        
        print("\n" + "="*70)
        print(f" RESUMEN: {success_count}/{len(logs)} archivos procesados")
        print("="*70)
        
        if success_count == 0:
            print("\n⚠️  No se pudieron descargar los archivos automáticamente")
            print("\n📌 SOLUCIONES ALTERNATIVAS:")
            print("\n1. **Descarga Manual vía Navegador:**")
            print(f"   - Inicia sesión en: https://{sf.sf_instance}")
            print("   - Ve a Setup → Event Monitoring → Event Log File Browser")
            print("   - O usa las URLs del servlet mostradas arriba")
            print("\n2. **Verifica Permisos:**")
            print("   - View Event Log Files")
            print("   - API Enabled")
            print("   - Modify All Data (para algunos tipos)")
            print("\n3. **Usa Workbench:**")
            print("   - https://workbench.developerforce.com")
            print("   - REST Explorer → GET /services/data/vXX.0/sobjects/EventLogFile/<ID>/LogFile")
        
    except Exception as e:
        print(f"\n❌ Error: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()