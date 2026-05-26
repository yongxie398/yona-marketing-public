from app.core.config import settings
from typing import Optional, Dict, Any


class SupabaseService:
    def __init__(self):
        self.client = None
        self.initialized = False
        self.connection_mode = "direct"  # direct, session, transaction
        
    def initialize(self) -> bool:
        """
        Initialize Supabase client if credentials are provided
        Supports both direct connections and Supavisor pooling
        """
        # Try to import the actual supabase client
        try:
            from supabase import create_client
        except ImportError:
            print("Supabase client not available")
            return False
            
        if settings.SUPABASE_URL and settings.SUPABASE_KEY:
            try:
                # Determine connection mode based on URL pattern
                if "pooler.supabase" in settings.SUPABASE_URL:
                    if ":6543" in settings.SUPABASE_URL:
                        self.connection_mode = "transaction"
                    elif ":5432" in settings.SUPABASE_URL:
                        self.connection_mode = "session"
                    else:
                        self.connection_mode = "pooler"
                else:
                    self.connection_mode = "direct"
                    
                print(f"Initializing Supabase with {self.connection_mode} mode")
                
                self.client = create_client(
                    settings.SUPABASE_URL, 
                    settings.SUPABASE_KEY
                )
                self.initialized = True
                return True
            except Exception as e:
                print(f"Failed to initialize Supabase client: {e}")
                self.initialized = False
                return False
        else:
            print("Supabase credentials not provided")
            self.initialized = False
            return False
    
    def get_client(self):
        """
        Get initialized Supabase client
        """
        if not self.initialized:
            self.initialize()
        return self.client
    
    def is_available(self) -> bool:
        """
        Check if Supabase is properly configured and available
        """
        return self.initialized and self.client is not None
    
    def get_project_url(self) -> Optional[str]:
        """
        Get the Supabase project URL
        """
        if self.is_available():
            return settings.SUPABASE_URL
        return None
    
    def get_connection_mode(self) -> str:
        """
        Get the current connection mode
        """
        return self.connection_mode
    
    # Database operations
    def insert(self, table: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Insert data into a table
        """
        if not self.is_available():
            # Fallback to in-memory storage
            return {"data": data, "status": "fallback"}
            
        try:
            if self.client:
                response = self.client.table(table).insert(data).execute()
                return {"data": response.data, "status": "success"}
            else:
                return {"error": "Client not initialized", "status": "error"}
        except Exception as e:
            return {"error": str(e), "status": "error"}
    
    def select(self, table: str, filters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Select data from a table
        """
        if not self.is_available():
            # Fallback to in-memory storage
            return {"data": [], "status": "fallback"}
            
        try:
            if self.client:
                query = self.client.table(table).select("*")
                if filters:
                    for key, value in filters.items():
                        query = query.eq(key, value)
                response = query.execute()
                return {"data": response.data, "status": "success"}
            else:
                return {"error": "Client not initialized", "status": "error"}
        except Exception as e:
            return {"error": str(e), "status": "error"}
    
    def update(self, table: str, data: Dict[str, Any], filters: Dict[str, Any]) -> Dict[str, Any]:
        """
        Update data in a table
        """
        if not self.is_available():
            # Fallback to in-memory storage
            return {"data": data, "status": "fallback"}
            
        try:
            if self.client:
                query = self.client.table(table).update(data)
                for key, value in filters.items():
                    query = query.eq(key, value)
                response = query.execute()
                return {"data": response.data, "status": "success"}
            else:
                return {"error": "Client not initialized", "status": "error"}
        except Exception as e:
            return {"error": str(e), "status": "error"}
    
    def delete(self, table: str, filters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Delete data from a table
        """
        if not self.is_available():
            # Fallback to in-memory storage
            return {"data": [], "status": "fallback"}
            
        try:
            if self.client:
                query = self.client.table(table).delete()
                if filters:
                    for key, value in filters.items():
                        # Handle different filter types
                        if key.endswith('__lt'):
                            query = query.lt(key[:-4], value)
                        elif key.endswith('__gt'):
                            query = query.gt(key[:-4], value)
                        elif key.endswith('__lte'):
                            query = query.lte(key[:-5], value)
                        elif key.endswith('__gte'):
                            query = query.gte(key[:-5], value)
                        else:
                            query = query.eq(key, value)
                response = query.execute()
                return {"data": response.data, "status": "success"}
            else:
                return {"error": "Client not initialized", "status": "error"}
        except Exception as e:
            return {"error": str(e), "status": "error"}

# Singleton instance
supabase_service = SupabaseService()