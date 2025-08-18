"""
Base repository class for PostgreSQL implementations.

Provides common functionality for all PostgreSQL repositories including
connection management, transaction handling, and common query patterns.
"""

import logging
from typing import Optional, Dict, Any, List, TypeVar, Generic
from datetime import datetime, timedelta
from uuid import uuid4

import asyncpg
from asyncpg import Record

from .connection_manager import PostgresConnectionManager

logger = logging.getLogger(__name__)

T = TypeVar('T')


class BasePostgresRepository(Generic[T]):
    """
    Base class for PostgreSQL repository implementations.
    
    Provides common database operations and patterns that can be
    inherited by specific repository implementations.
    """
    
    def __init__(
        self,
        connection_manager: PostgresConnectionManager,
        table_name: str,
        schema_name: str = 'salesforce_logs'
    ):
        """
        Initialize the base repository.
        
        Args:
            connection_manager: PostgreSQL connection manager
            table_name: Name of the database table
            schema_name: Database schema name
        """
        self._conn_manager = connection_manager
        self._table_name = table_name
        self._schema_name = schema_name
        self._table_ref = f"{schema_name}.{table_name}"
    
    def _generate_id(self) -> str:
        """Generate a unique identifier."""
        return str(uuid4())
    
    def _build_where_clause(
        self,
        conditions: Dict[str, Any],
        param_offset: int = 1
    ) -> tuple[str, list]:
        """
        Build a WHERE clause from conditions dictionary.
        
        Args:
            conditions: Dictionary of column names to values
            param_offset: Starting parameter number for placeholders
            
        Returns:
            Tuple of (WHERE clause string, parameter values list)
        """
        if not conditions:
            return "", []
            
        clauses = []
        params = []
        param_num = param_offset
        
        for column, value in conditions.items():
            if value is None:
                clauses.append(f"{column} IS NULL")
            elif isinstance(value, (list, tuple)):
                if value:
                    placeholders = ', '.join(f"${i}" for i in range(param_num, param_num + len(value)))
                    clauses.append(f"{column} IN ({placeholders})")
                    params.extend(value)
                    param_num += len(value)
            elif isinstance(value, dict):
                # Handle special operators
                for op, val in value.items():
                    if op == '$gte':
                        clauses.append(f"{column} >= ${param_num}")
                        params.append(val)
                        param_num += 1
                    elif op == '$lte':
                        clauses.append(f"{column} <= ${param_num}")
                        params.append(val)
                        param_num += 1
                    elif op == '$gt':
                        clauses.append(f"{column} > ${param_num}")
                        params.append(val)
                        param_num += 1
                    elif op == '$lt':
                        clauses.append(f"{column} < ${param_num}")
                        params.append(val)
                        param_num += 1
                    elif op == '$like':
                        clauses.append(f"{column} LIKE ${param_num}")
                        params.append(val)
                        param_num += 1
                    elif op == '$ilike':
                        clauses.append(f"{column} ILIKE ${param_num}")
                        params.append(val)
                        param_num += 1
            else:
                clauses.append(f"{column} = ${param_num}")
                params.append(value)
                param_num += 1
        
        where_clause = " WHERE " + " AND ".join(clauses) if clauses else ""
        return where_clause, params
    
    def _build_update_clause(
        self,
        updates: Dict[str, Any],
        param_offset: int = 1
    ) -> tuple[str, list]:
        """
        Build an UPDATE SET clause from updates dictionary.
        
        Args:
            updates: Dictionary of column names to new values
            param_offset: Starting parameter number for placeholders
            
        Returns:
            Tuple of (SET clause string, parameter values list)
        """
        if not updates:
            return "", []
            
        clauses = []
        params = []
        param_num = param_offset
        
        for column, value in updates.items():
            clauses.append(f"{column} = ${param_num}")
            params.append(value)
            param_num += 1
        
        set_clause = "SET " + ", ".join(clauses)
        return set_clause, params
    
    async def _acquire_lock(
        self,
        lock_key: str,
        locked_by: str,
        timeout_seconds: int = 300
    ) -> bool:
        """
        Acquire a distributed lock.
        
        Args:
            lock_key: Unique key for the lock
            locked_by: Identifier of the lock holder
            timeout_seconds: Lock timeout in seconds
            
        Returns:
            True if lock acquired, False otherwise
        """
        expires_at = datetime.utcnow() + timedelta(seconds=timeout_seconds)
        
        # Try to insert the lock
        try:
            await self._conn_manager.execute(
                """
                INSERT INTO salesforce_logs.distributed_locks 
                (lock_key, locked_by, expires_at)
                VALUES ($1, $2, $3)
                ON CONFLICT (lock_key) DO NOTHING
                """,
                lock_key, locked_by, expires_at
            )
            
            # Check if we got the lock
            result = await self._conn_manager.fetchrow(
                """
                SELECT locked_by, expires_at 
                FROM salesforce_logs.distributed_locks 
                WHERE lock_key = $1
                """,
                lock_key
            )
            
            if result and result['locked_by'] == locked_by:
                return True
                
            # Check if existing lock is expired
            if result and result['expires_at'] < datetime.utcnow():
                # Try to update expired lock
                updated = await self._conn_manager.execute(
                    """
                    UPDATE salesforce_logs.distributed_locks 
                    SET locked_by = $1, locked_at = CURRENT_TIMESTAMP, expires_at = $2
                    WHERE lock_key = $3 AND expires_at < CURRENT_TIMESTAMP
                    """,
                    locked_by, expires_at, lock_key
                )
                return 'UPDATE' in updated
                
            return False
            
        except Exception as e:
            logger.error(f"Failed to acquire lock {lock_key}: {e}")
            return False
    
    async def _release_lock(
        self,
        lock_key: str,
        locked_by: str
    ) -> bool:
        """
        Release a distributed lock.
        
        Args:
            lock_key: Unique key for the lock
            locked_by: Identifier of the lock holder
            
        Returns:
            True if lock released, False otherwise
        """
        try:
            result = await self._conn_manager.execute(
                """
                DELETE FROM salesforce_logs.distributed_locks 
                WHERE lock_key = $1 AND locked_by = $2
                """,
                lock_key, locked_by
            )
            return 'DELETE' in result
        except Exception as e:
            logger.error(f"Failed to release lock {lock_key}: {e}")
            return False
    
    async def _count_by_conditions(
        self,
        conditions: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        Count records matching conditions.
        
        Args:
            conditions: Optional filter conditions
            
        Returns:
            Count of matching records
        """
        where_clause, params = self._build_where_clause(conditions or {})
        
        query = f"SELECT COUNT(*) FROM {self._table_ref} {where_clause}"
        
        count = await self._conn_manager.fetchval(query, *params)
        return count or 0
    
    async def _exists_by_conditions(
        self,
        conditions: Dict[str, Any]
    ) -> bool:
        """
        Check if any records exist matching conditions.
        
        Args:
            conditions: Filter conditions
            
        Returns:
            True if records exist, False otherwise
        """
        where_clause, params = self._build_where_clause(conditions)
        
        query = f"SELECT EXISTS(SELECT 1 FROM {self._table_ref} {where_clause})"
        
        return await self._conn_manager.fetchval(query, *params)
    
    async def _delete_by_conditions(
        self,
        conditions: Dict[str, Any]
    ) -> int:
        """
        Delete records matching conditions.
        
        Args:
            conditions: Filter conditions
            
        Returns:
            Number of records deleted
        """
        where_clause, params = self._build_where_clause(conditions)
        
        if not where_clause:
            raise ValueError("Cannot delete without conditions")
        
        query = f"DELETE FROM {self._table_ref} {where_clause} RETURNING id"
        
        results = await self._conn_manager.fetch(query, *params)
        return len(results)
    
    async def _batch_insert(
        self,
        records: List[Dict[str, Any]],
        returning_columns: Optional[List[str]] = None
    ) -> List[Record]:
        """
        Insert multiple records in a batch.
        
        Args:
            records: List of record dictionaries
            returning_columns: Columns to return after insert
            
        Returns:
            List of inserted records (if returning_columns specified)
        """
        if not records:
            return []
        
        # Get column names from first record
        columns = list(records[0].keys())
        
        # Build VALUES clause with placeholders
        values_placeholders = []
        params = []
        param_num = 1
        
        for record in records:
            record_placeholders = []
            for col in columns:
                record_placeholders.append(f"${param_num}")
                params.append(record.get(col))
                param_num += 1
            values_placeholders.append(f"({', '.join(record_placeholders)})")
        
        columns_str = ', '.join(columns)
        values_str = ', '.join(values_placeholders)
        
        query = f"INSERT INTO {self._table_ref} ({columns_str}) VALUES {values_str}"
        
        if returning_columns:
            returning_str = ', '.join(returning_columns)
            query += f" RETURNING {returning_str}"
            return await self._conn_manager.fetch(query, *params)
        else:
            await self._conn_manager.execute(query, *params)
            return []
    
    async def _update_with_version_check(
        self,
        record_id: str,
        updates: Dict[str, Any],
        current_version: int
    ) -> Optional[Record]:
        """
        Update a record with optimistic concurrency control.
        
        Args:
            record_id: Record identifier
            updates: Updates to apply
            current_version: Expected current version
            
        Returns:
            Updated record if successful, None if version conflict
        """
        # Increment version
        updates['version'] = current_version + 1
        updates['updated_at'] = datetime.utcnow()
        
        set_clause, params = self._build_update_clause(updates)
        
        # Add WHERE conditions
        params.extend([record_id, current_version])
        
        query = f"""
        UPDATE {self._table_ref}
        {set_clause}
        WHERE id = ${len(params) - 1} AND version = ${len(params)}
        RETURNING *
        """
        
        return await self._conn_manager.fetchrow(query, *params)
    
    def _record_to_dict(self, record: Optional[Record]) -> Optional[Dict[str, Any]]:
        """
        Convert an asyncpg Record to a dictionary.
        
        Args:
            record: Database record
            
        Returns:
            Dictionary representation or None
        """
        if record is None:
            return None
        return dict(record)
    
    def _records_to_dicts(self, records: List[Record]) -> List[Dict[str, Any]]:
        """
        Convert a list of asyncpg Records to dictionaries.
        
        Args:
            records: List of database records
            
        Returns:
            List of dictionary representations
        """
        return [dict(record) for record in records]