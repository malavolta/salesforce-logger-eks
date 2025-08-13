#!/usr/bin/env python3
"""
Extrae y decodifica el contenido completo de los Event Log Files de Salesforce
El campo LogFile contiene datos CSV codificados en BASE64
"""

import os
import sys
import json
import base64
import csv
import io
from datetime import datetime, timedelta
from dotenv import load_dotenv
from simple_salesforce import Salesforce
import pandas as pd

# Load environment
load_dotenv('.env.local')

def connect_salesforce():
    """Conectar a Salesforce"""
    print("Conectando a Salesforce...")
    sf = Salesforce(
        username=os.getenv('SF_USERNAME'),
        password=os.getenv('SF_PASSWORD'),
        security_token=os.getenv('SF_TOKEN'),
        domain=os.getenv('SF_DOMAIN', 'login')
    )
    print(f"✅ Conectado a: {sf.base_url}\n")
    return sf

def decode_log_file(log_file_base64):
    """Decodifica el contenido BASE64 del LogFile"""
    import gzip
    
    try:
        # Decodificar BASE64
        decoded_bytes = base64.b64decode(log_file_base64)
        
        # Verificar si está comprimido (gzip)
        if decoded_bytes[:2] == b'\x1f\x8b':  # Magic number de gzip
            print("  📦 Detectado formato GZIP, descomprimiendo...")
            decoded_bytes = gzip.decompress(decoded_bytes)
        
        # Intentar diferentes encodings
        encodings = ['utf-8', 'utf-16', 'utf-16-le', 'utf-16-be', 'latin-1', 'iso-8859-1']
        
        for encoding in encodings:
            try:
                csv_content = decoded_bytes.decode(encoding)
                print(f"  ✅ Decodificado exitosamente con encoding: {encoding}")
                return csv_content
            except UnicodeDecodeError:
                continue
        
        # Si ningún encoding funciona, intentar ignorar errores
        print("  ⚠️  Usando decodificación con errores ignorados")
        csv_content = decoded_bytes.decode('utf-8', errors='ignore')
        return csv_content
        
    except Exception as e:
        print(f"  ❌ Error decodificando: {str(e)}")
        # Intentar ver los primeros bytes para debug
        try:
            print(f"  🔍 Primeros 20 bytes: {decoded_bytes[:20]}")
        except:
            pass
        return None

def parse_csv_content(csv_content, event_type):
    """Parsea el contenido CSV y extrae detalles"""
    try:
        # Convertir CSV string a DataFrame
        df = pd.read_csv(io.StringIO(csv_content))
        
        print(f"  📊 Encontrados {len(df)} registros")
        print(f"  📋 Columnas disponibles ({len(df.columns)} total):")
        
        # Mostrar primeras 20 columnas
        for i, col in enumerate(df.columns[:20], 1):
            print(f"     {i:2}. {col}")
        
        if len(df.columns) > 20:
            print(f"     ... y {len(df.columns) - 20} columnas más")
        
        return df
        
    except Exception as e:
        print(f"  ❌ Error parseando CSV: {str(e)}")
        return None

def analyze_api_calls(df, event_type):
    """Analiza y muestra detalles de las llamadas API"""
    print("\n  🔍 ANÁLISIS DETALLADO DE LLAMADAS:")
    print("  " + "="*50)
    
    if event_type == 'RestApi':
        # Campos importantes para REST API
        important_fields = ['TIMESTAMP', 'USER_NAME', 'URI', 'METHOD', 
                          'STATUS_CODE', 'CPU_TIME', 'RUN_TIME', 'DB_TOTAL_TIME',
                          'REQUEST_SIZE', 'RESPONSE_SIZE', 'CLIENT_IP', 'USER_TYPE',
                          'SESSION_KEY', 'REQUEST_ID', 'API_VERSION']
        
        # Filtrar solo campos que existen
        available = [f for f in important_fields if f in df.columns]
        
        if 'URI' in df.columns:
            print("\n  📌 TOP 10 ENDPOINTS MÁS LLAMADOS:")
            uri_counts = df['URI'].value_counts().head(10)
            for uri, count in uri_counts.items():
                print(f"     {count:4} llamadas -> {uri}")
        
        if 'METHOD' in df.columns:
            print("\n  📊 MÉTODOS HTTP USADOS:")
            method_counts = df['METHOD'].value_counts()
            for method, count in method_counts.items():
                print(f"     {method}: {count} llamadas")
        
        if 'USER_NAME' in df.columns:
            print("\n  👤 TOP USUARIOS POR LLAMADAS:")
            user_counts = df['USER_NAME'].value_counts().head(5)
            for user, count in user_counts.items():
                print(f"     {user}: {count} llamadas")
        
        # Mostrar 5 llamadas de ejemplo con todos los detalles
        print("\n  📝 EJEMPLOS DE LLAMADAS CON DETALLES COMPLETOS:")
        print("  " + "-"*50)
        
        sample_df = df[available].head(5)
        for idx, row in sample_df.iterrows():
            print(f"\n  🔸 Llamada #{idx + 1}:")
            for field in available:
                value = row.get(field, 'N/A')
                if pd.notna(value):
                    print(f"     {field:20}: {value}")
    
    elif event_type == 'API':
        # Campos para SOAP API
        important_fields = ['TIMESTAMP', 'API_TYPE', 'API_VERSION', 'CLIENT_NAME',
                          'METHOD_NAME', 'USER_NAME', 'REQUEST_SIZE', 'RESPONSE_SIZE',
                          'CPU_TIME', 'RUN_TIME', 'DB_TOTAL_TIME', 'STATUS']
        
        available = [f for f in important_fields if f in df.columns]
        
        if 'METHOD_NAME' in df.columns:
            print("\n  📌 MÉTODOS SOAP MÁS USADOS:")
            method_counts = df['METHOD_NAME'].value_counts().head(10)
            for method, count in method_counts.items():
                print(f"     {count:4} llamadas -> {method}")
        
        sample_df = df[available].head(5) if available else df.head(5)
        for idx, row in sample_df.iterrows():
            print(f"\n  🔸 Llamada SOAP #{idx + 1}:")
            for field in available:
                value = row.get(field, 'N/A')
                if pd.notna(value):
                    print(f"     {field:20}: {value}")
    
    elif event_type == 'ApexCallout':
        # Campos para Apex Callouts
        important_fields = ['TIMESTAMP', 'URL', 'METHOD', 'REQUEST_SIZE',
                          'RESPONSE_SIZE', 'TIME', 'SUCCESS', 'USER_NAME']
        
        available = [f for f in important_fields if f in df.columns]
        
        if 'URL' in df.columns:
            print("\n  🌐 URLs EXTERNAS LLAMADAS:")
            url_counts = df['URL'].value_counts().head(10)
            for url, count in url_counts.items():
                print(f"     {count:4} llamadas -> {url}")
        
        sample_df = df[available].head(5) if available else df.head(5)
        for idx, row in sample_df.iterrows():
            print(f"\n  🔸 Callout #{idx + 1}:")
            for field in available:
                value = row.get(field, 'N/A')
                if pd.notna(value):
                    print(f"     {field:20}: {value}")

def main():
    print("="*70)
    print(" EXTRACTOR DE DETALLES DE EVENT LOG FILES - SALESFORCE")
    print("="*70 + "\n")
    
    sf = connect_salesforce()
    
    # Query para obtener los Event Log Files
    print("📥 Obteniendo Event Log Files...")
    
    query = """
        SELECT Id, EventType, LogDate, LogFileLength, LogFile, Interval
        FROM EventLogFile
        WHERE EventType IN ('RestApi', 'API', 'ApexCallout', 'MetadataApiOperation')
        ORDER BY LogDate DESC
        LIMIT 5
    """
    
    try:
        result = sf.query(query)
        logs = result.get('records', [])
        
        print(f"✅ Encontrados {len(logs)} archivos de log\n")
        
        if not logs:
            print("❌ No se encontraron Event Log Files")
            print("\nIntentando buscar CUALQUIER Event Log File...")
            
            query_any = "SELECT Id, EventType, LogDate, LogFileLength FROM EventLogFile ORDER BY LogDate DESC LIMIT 10"
            result_any = sf.query(query_any)
            
            if result_any.get('records'):
                print("\n📋 Event Types disponibles:")
                for log in result_any['records']:
                    print(f"   - {log['EventType']}: {log['LogDate']} ({log.get('LogFileLength', 0)} bytes)")
            return
        
        # Procesar cada log
        for i, log in enumerate(logs, 1):
            print(f"\n{'='*70}")
            print(f" LOG {i}/{len(logs)}: {log['EventType']}")
            print(f"{'='*70}")
            print(f"  📅 Fecha: {log['LogDate']}")
            print(f"  📦 Tamaño: {log.get('LogFileLength', 0):,} bytes")
            print(f"  🔑 ID: {log['Id']}")
            
            # Verificar si hay contenido en LogFile
            if not log.get('LogFile'):
                print("  ⚠️  No hay campo LogFile en este registro")
                continue
            
            print(f"\n  🔓 Decodificando contenido BASE64...")
            
            # Decodificar el contenido BASE64
            csv_content = decode_log_file(log['LogFile'])
            
            if csv_content:
                print("  ✅ Contenido decodificado exitosamente")
                
                # Parsear CSV
                df = parse_csv_content(csv_content, log['EventType'])
                
                if df is not None and not df.empty:
                    # Analizar las llamadas
                    analyze_api_calls(df, log['EventType'])
                    
                    # Guardar a archivo CSV
                    filename = f"{log['EventType']}_{log['LogDate'].replace(':', '-').replace('+', '_')}.csv"
                    df.to_csv(filename, index=False)
                    print(f"\n  💾 Datos completos guardados en: {filename}")
                    print(f"     ({len(df)} registros, {len(df.columns)} columnas)")
            else:
                print("  ❌ No se pudo decodificar el contenido")
        
        print("\n" + "="*70)
        print(" ✅ EXTRACCIÓN COMPLETADA")
        print("="*70)
        print("\n📌 Los archivos CSV contienen TODOS los detalles de cada llamada API")
        print("   Puedes abrirlos en Excel o importarlos a tu base de datos para análisis")
        
    except Exception as e:
        print(f"\n❌ Error: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()