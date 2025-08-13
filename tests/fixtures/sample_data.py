"""
Sample data fixtures for testing
"""
from datetime import datetime, timedelta
from typing import List, Dict
import random

from src.models.api_call import ApiCall


def create_sample_api_calls(count: int = 10, event_log_id: str = "TEST_ELF_001") -> List[ApiCall]:
    """Create sample API call objects for testing"""
    api_calls = []
    base_time = datetime.utcnow() - timedelta(hours=1)
    
    methods = ['GET', 'POST', 'PUT', 'DELETE', 'PATCH']
    entities = ['Account', 'Contact', 'Opportunity', 'Lead', 'Case']
    
    for i in range(count):
        # Most calls should be successful, some failures for realistic testing
        is_successful = i < count * 0.8  # 80% success rate
        
        api_call = ApiCall(
            request_id=f'TEST_REQ_{i:06d}',
            event_log_id=event_log_id,
            event_type='RestApi',
            timestamp=base_time + timedelta(minutes=i),
            organization_id='00D1U0000012Rk1',
            user_id=f'0051U000004{i:04d}',
            uri=f'/services/data/v60.0/sobjects/{random.choice(entities)}/{i}',
            method=random.choice(methods),
            status_code=200 if is_successful else random.choice([400, 401, 403, 404, 500]),
            request_status='S' if is_successful else 'F',
            run_time=random.randint(10, 1000),
            cpu_time=random.randint(5, 500),
            request_size=random.randint(100, 5000),
            response_size=random.randint(200, 10000),
            entity_name=random.choice(entities) if is_successful else None,
            client_ip=f'192.168.1.{random.randint(1, 254)}',
            user_agent='SalesforceTestClient/1.0'
        )
        api_calls.append(api_call)
    
    return api_calls


def create_sample_restapi_csv() -> str:
    """Create sample RestApi CSV content"""
    header = "EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,RUN_TIME,CPU_TIME,URI,SESSION_KEY,LOGIN_KEY,USER_TYPE,REQUEST_STATUS,DB_TOTAL_TIME,METHOD,MEDIA_TYPE,STATUS_CODE,USER_AGENT,ROWS_PROCESSED,NUMBER_FIELDS,DB_BLOCKS,DB_CPU_TIME,REQUEST_SIZE,RESPONSE_SIZE,ENTITY_NAME,CONNECTED_APP_ID,CLIENT_NAME,EXCEPTION_MESSAGE,QUERY,TIMESTAMP_DERIVED,USER_ID_DERIVED,CLIENT_IP,URI_ID_DERIVED"
    
    rows = [
        "RestApi,20250813123215.543,54g3xYl1FXCgCBl7DXpdgF,00D1U0000012Rk1,0051U0000042tPb,129,36,/services/data/v60.0/query,UPpXUoeAbGwx8orQ,wKUT70mRo+eyhtoL,Standard,S,75600947,GET,application/json;charset=UTF-8,200,5400,1.0,1.0,14.0,0.0,0,178,Account,8881U0000023RdM,TestClient,,,2025-08-13T12:32:15.544Z,0051U0000042tPbQAI,192.168.1.100,",
        "RestApi,20250813123216.67,54g3xZdXjflNXBGPgO_Kkk,00D1U0000012Rk1,0051U0000042tPb,21,14,/services/data/v60.0/sobjects/Contact,UPpXUoeAbGwx8orQ,wKUT70mRo+eyhtoL,Standard,S,4252885,POST,application/json;charset=UTF-8,201,5400,1.0,1.0,11.0,0.0,156,298,Contact,8881U0000023RdM,TestClient,,,2025-08-13T12:32:16.673Z,0051U0000042tPbQAI,192.168.1.100,",
        "RestApi,20250813123217.82,54g3xZkHJdznmRl7DXpdLF,00D1U0000012Rk1,0051U0000042tPb,44,28,/services/data/v60.0/sobjects/Opportunity/001XX000004DdNK,UPpXUoeAbGwx8orQ,wKUT70mRo+eyhtoL,Standard,F,10181454,DELETE,application/json;charset=UTF-8,500,5400,0.0,0.0,7.0,0.0,0,0,Opportunity,8881U0000023RdM,TestClient,INVALID_ID,,,2025-08-13T12:32:17.820Z,0051U0000042tPbQAI,192.168.1.100,"
    ]
    
    return "\\n".join([header] + rows)


def create_sample_api_csv() -> str:
    """Create sample API CSV content"""
    header = "EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,RUN_TIME,CPU_TIME,URI,SESSION_KEY,LOGIN_KEY,USER_TYPE,REQUEST_STATUS,DB_TOTAL_TIME,API_TYPE,API_VERSION,CLIENT_NAME,METHOD_NAME,ENTITY_NAME,ROWS_PROCESSED,REQUEST_SIZE,RESPONSE_SIZE,DB_BLOCKS,DB_CPU_TIME,EXCEPTION_MESSAGE,QUERY,TIMESTAMP_DERIVED,USER_ID_DERIVED,CLIENT_IP,URI_ID_DERIVED"
    
    rows = [
        "API,20250813214348.023,54gY2nGFwbDpdBGPgOXRyk,00D1U0000012Rk1,0051U0000042tPb,20,10,Api,nLGI1lqDIPOmcH5g,,Standard,,10148214,P,63.0,TestClient,get_user_info,,,557,1516,214,0,,,2025-08-13T21:43:48.025Z,0051U0000042tPbQAI,192.168.1.100,",
        "API,20250813214539.754,54gY9FdO_MAF_Bl7DWOkfk,00D1U0000012Rk1,0051U0000042tPb,780,257,Api,NiD9GVcQsbZAKj6C,3zJx0yvEOCZCgGxy,Standard,,343251951,S,64.0,TestClient,execute_anonymous_apex,,0.0,11707,156665,4859,70,,,2025-08-13T21:45:39.750Z,0051U0000042tPbQAI,192.168.1.100,"
    ]
    
    return "\\n".join([header] + rows)


def create_sample_event_log_files() -> List[Dict]:
    """Create sample EventLogFile records"""
    base_date = datetime.utcnow() - timedelta(days=1)
    
    return [
        {
            'Id': 'ATK000000001PZaeOAG',
            'EventType': 'RestApi',
            'LogDate': base_date.isoformat() + 'Z',
            'LogFile': '/services/data/v60.0/sobjects/EventLogFile/ATK000000001PZaeOAG/LogFile',
            'LogFileLength': 50000,
            'CreatedDate': (base_date + timedelta(hours=1)).isoformat() + 'Z'
        },
        {
            'Id': 'ATK000000001PZafOAG',
            'EventType': 'API',
            'LogDate': base_date.isoformat() + 'Z',
            'LogFile': '/services/data/v60.0/sobjects/EventLogFile/ATK000000001PZafOAG/LogFile',
            'LogFileLength': 75000,
            'CreatedDate': (base_date + timedelta(hours=1)).isoformat() + 'Z'
        }
    ]


def create_performance_test_data(record_count: int = 10000) -> List[ApiCall]:
    """Create large dataset for performance testing"""
    api_calls = []
    base_time = datetime.utcnow() - timedelta(hours=24)
    
    # Simulate realistic distribution
    event_types = ['RestApi', 'API']
    methods = ['GET', 'POST', 'PUT', 'DELETE']
    entities = ['Account', 'Contact', 'Opportunity', 'Lead', 'Case', 'Campaign', 'Asset']
    
    for i in range(record_count):
        event_type = random.choice(event_types)
        method = random.choice(methods) if event_type == 'RestApi' else None
        
        # Simulate realistic timing patterns (business hours bias)
        hour_offset = random.gauss(12, 4)  # Normal distribution around noon
        hour_offset = max(0, min(23, hour_offset))  # Clamp to 0-23
        
        timestamp = base_time + timedelta(
            hours=hour_offset,
            minutes=random.randint(0, 59),
            seconds=random.randint(0, 59)
        )
        
        # Realistic performance metrics
        base_runtime = 50 if method == 'GET' else 200
        runtime = max(1, int(random.lognormvariate(
            mu=math.log(base_runtime), 
            sigma=1.0
        )))
        
        api_call = ApiCall(
            request_id=f'PERF_TEST_{i:08d}',
            event_log_id=f'PERF_ELF_{i // 1000:03d}',
            event_type=event_type,
            timestamp=timestamp,
            organization_id='00D1U0000012Rk1',
            user_id=f'0051U000004{(i % 100):02d}ABC',
            uri=f'/services/data/v60.0/sobjects/{random.choice(entities)}/{i}',
            method=method,
            status_code=random.choices(
                [200, 201, 400, 401, 403, 404, 500],
                weights=[50, 10, 5, 2, 2, 3, 1]  # Realistic distribution
            )[0],
            request_status='S' if random.random() < 0.95 else 'F',
            run_time=runtime,
            cpu_time=max(1, runtime // 3 + random.randint(-10, 10)),
            request_size=random.randint(100, 2000),
            response_size=random.randint(200, 5000),
            entity_name=random.choice(entities),
            client_ip=f'10.{random.randint(0, 255)}.{random.randint(0, 255)}.{random.randint(1, 254)}',
            user_agent=random.choice([
                'SalesforceClient/1.0',
                'Lightning/1.0',
                'Mobile/1.0',
                'API/1.0'
            ])
        )
        api_calls.append(api_call)
    
    return api_calls


# Import math for performance test data
import math