#!/usr/bin/env python3
"""
Script correcto para descargar y decodificar Event Log Files de Salesforce
Usa el método restful() de simple_salesforce para obtener el contenido real
"""

import os
import sys
import base64
import gzip
import csv
import io
from datetime import datetime, timedelta
from dotenv import load_dotenv
from simple_salesforce import Salesforce
import pandas as pd
import requests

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
    print(f"✅ Conectado exitosamente\n")
    return sf

def download_and_decode_log(sf, log_file_path):
    """
    Descarga y decodifica el contenido del Event Log File
    El LogFile path es relativo, necesitamos usar restful() correctamente
    """
    try:
        print(f"  📥 Descargando: {log_file_path}")
        
        # Usar el método restful de simple_salesforce
        # El path ya viene como /services/data/vXX.X/sobjects/EventLogFile/ID/LogFile
        response = sf.restful(log_file_path, method='GET')
        
        # El response puede venir en diferentes formatos
        if isinstance(response, str):
            # Si es string, probablemente ya es el CSV
            return response
        elif isinstance(response, bytes):
            # Si es bytes, intentar decodificar
            try:
                # Intentar como gzip primero
                if response[:2] == b'\x1f\x8b':
                    print("  📦 Formato GZIP detectado, descomprimiendo...")
                    decompressed = gzip.decompress(response)
                    return decompressed.decode('utf-8')
                else:
                    # Intentar decodificar directamente
                    return response.decode('utf-8')
            except:
                # Si falla, intentar como latin-1
                return response.decode('latin-1', errors='ignore')
        elif isinstance(response, dict):
            # Si es dict, buscar el campo que contiene los datos
            if 'Body' in response:
                return download_and_decode_log(sf, response['Body'])
            else:
                print(f"  ⚠️  Respuesta inesperada (dict): {list(response.keys())}")
                return None
        else:
            print(f"  ⚠️  Tipo de respuesta inesperado: {type(response)}")
            return None
            
    except Exception as e:
        error_msg = str(e)
        if '404' in error_msg or 'NOT_FOUND' in error_msg:
            print(f"  ❌ Error 404: El archivo no está disponible")
            print(f"     Esto puede deberse a:")
            print(f"     - El archivo tiene más de 24-48 horas")
            print(f"     - Permisos insuficientes")
            print(f"     - Event Monitoring no está completamente habilitado")
        else:
            print(f"  ❌ Error descargando: {error_msg}")
        return None

def parse_csv_content(csv_content):
    """Parsea el contenido CSV y retorna un DataFrame"""
    try:
        # Intentar parsear como CSV
        df = pd.read_csv(io.StringIO(csv_content))
        return df
    except:
        try:
            # Intentar como TSV (tab-separated)
            df = pd.read_csv(io.StringIO(csv_content), sep='\t')
            return df
        except Exception as e:
            print(f"  ❌ Error parseando CSV: {str(e)}")
            return None

def analyze_api_logs(df, event_type):
    """Analiza y muestra los detalles de las llamadas API"""
    print(f"\n  📊 ANÁLISIS DE {event_type}:")
    print("  " + "="*60)
    
    # Mostrar columnas disponibles
    print(f"  Columnas disponibles ({len(df.columns)}):")
    for i, col in enumerate(df.columns[:15], 1):
        print(f"    {i:2}. {col}")
    
    if len(df.columns) > 15:
        print(f"    ... y {len(df.columns) - 15} columnas más")
    
    print(f"\n  Total de registros: {len(df)}")
    
    # Análisis específico por tipo
    if event_type == 'RestApi':
        if 'URI' in df.columns:
            print("\n  🔝 TOP 10 ENDPOINTS:")
            uri_counts = df['URI'].value_counts().head(10)
            for uri, count in uri_counts.items():
                print(f"    {count:4}x → {uri}")
        
        if 'METHOD' in df.columns:
            print("\n  📊 MÉTODOS HTTP:")
            for method, count in df['METHOD'].value_counts().items():
                print(f"    {method}: {count} llamadas")
        
        # Mostrar ejemplos detallados
        print("\n  📝 EJEMPLOS DE LLAMADAS:")
        important_cols = ['TIMESTAMP', 'URI', 'METHOD', 'USER_NAME', 'STATUS_CODE', 
                         'CPU_TIME', 'RUN_TIME', 'REQUEST_SIZE', 'RESPONSE_SIZE']
        available_cols = [col for col in important_cols if col in df.columns]
        
        if available_cols:
            sample = df[available_cols].head(3)
            for idx, row in sample.iterrows():
                print(f"\n    Llamada #{idx + 1}:")
                for col in available_cols:
                    if pd.notna(row[col]):
                        print(f"      {col}: {row[col]}")
    
    elif event_type == 'API':
        if 'METHOD_NAME' in df.columns:
            print("\n  🔝 TOP MÉTODOS SOAP:")
            method_counts = df['METHOD_NAME'].value_counts().head(10)
            for method, count in method_counts.items():
                print(f"    {count:4}x → {method}")
    
    elif event_type == 'ApexCallout':
        if 'URL' in df.columns:
            print("\n  🌐 URLS EXTERNAS:")
            url_counts = df['URL'].value_counts().head(10)
            for url, count in url_counts.items():
                print(f"    {count:4}x → {url}")

def main():
    print("="*70)
    print(" DESCARGA CORRECTA DE EVENT LOG FILES - SALESFORCE")
    print("="*70 + "\n")
    
    sf = connect_salesforce()
    
    # Query para obtener Event Log Files recientes
    print("🔍 Buscando Event Log Files...")
    
    # Intentar últimas 48 horas para asegurar que encontremos algo
    query = """
        SELECT Id, EventType, LogDate, LogFileLength, LogFile, CreatedDate, Interval
        FROM EventLogFile
        WHERE EventType IN ('RestApi', 'API', 'ApexCallout', 'MetadataApiOperation', 'ApiTotalUsage')
        ORDER BY LogDate DESC
        LIMIT 10
    """
    
    try:
        result = sf.query(query)
        logs = result.get('records', [])
        
        print(f"✅ Encontrados {len(logs)} archivos de log\n")
        
        if not logs:
            print("❌ No se encontraron Event Log Files de APIs")
            
            # Buscar cualquier log disponible
            query_any = "SELECT Id, EventType, LogDate, CreatedDate FROM EventLogFile ORDER BY LogDate DESC LIMIT 10"
            result_any = sf.query(query_any)
            
            if result_any.get('records'):
                print("\n📋 Logs disponibles (todos los tipos):")
                for log in result_any['records']:
                    print(f"  - {log['EventType']}: {log['LogDate']}")
                print("\n💡 Tip: Los Event Log Files se generan cada 24 horas")
                print("   Pueden tener un retraso de hasta 3 horas")
            return
        
        success_count = 0
        
        # Procesar cada log
        for log in logs:
            print(f"\n{'='*70}")
            print(f" {log['EventType']} - {log['LogDate']}")
            print(f"{'='*70}")
            print(f"  ID: {log['Id']}")
            print(f"  Tamaño: {log.get('LogFileLength', 0):,} bytes")
            print(f"  Creado: {log.get('CreatedDate', 'N/A')}")
            
            if not log.get('LogFile'):
                print("  ⚠️  No hay campo LogFile")
                continue
            
            # Descargar y decodificar
            csv_content = download_and_decode_log(sf, log['LogFile'])
            
            if csv_content:
                print("  ✅ Contenido descargado exitosamente")
                
                # Parsear CSV
                df = parse_csv_content(csv_content)
                
                if df is not None and not df.empty:
                    success_count += 1
                    
                    # Analizar contenido
                    analyze_api_logs(df, log['EventType'])
                    
                    # Guardar a archivo
                    filename = f"{log['EventType']}_{log['Id']}.csv"
                    df.to_csv(filename, index=False)
                    print(f"\n  💾 Guardado en: {filename}")
                    print(f"     ({len(df)} registros, {len(df.columns)} columnas)")
                else:
                    print("  ⚠️  No se pudo parsear el contenido")
            else:
                print("  ❌ No se pudo descargar el contenido")
        
        print("\n" + "="*70)
        print(f" RESUMEN: {success_count}/{len(logs)} archivos procesados exitosamente")
        print("="*70)
        
        if success_count > 0:
            print("\n✅ Los archivos CSV contienen todos los detalles de cada llamada")
            print("   Puedes abrirlos en Excel o importarlos a tu base de datos")
        else:
            print("\n⚠️  No se pudieron descargar los archivos")
            print("\nPosibles causas:")
            print("  1. Los archivos tienen más de 48 horas (Salesforce los elimina)")
            print("  2. Event Monitoring no está completamente habilitado")
            print("  3. El usuario necesita permisos adicionales:")
            print("     - View Event Log Files")
            print("     - API Enabled")
            print("     - View All Data (recomendado)")
            print("\n💡 Solución: Contacta a tu administrador de Salesforce")
        
    except Exception as e:
        print(f"\n❌ Error: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()