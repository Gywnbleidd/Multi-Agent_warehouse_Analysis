from fastapi import APIRouter

from config import settings
from database import test_snowflake_connection
from schemas.system import HealthCheckResponse, SystemInfoResponse, SystemStatusResponse
from services.rag_service import rag_service

router = APIRouter(tags=["Health and System"], prefix="/system")

@router.get("/health", response_model=HealthCheckResponse)
async def health_check():
    """Endpoint to check the health of the application."""
    return {"status": "healthy", "version": settings.APP_VERSION}

@router.get("/status", response_model=SystemStatusResponse)
async def system_status():
    """Endpoint to check the status of various system components."""
    snowflake_connected = await test_snowflake_connection()
    rag_status= await rag_service.get_vector_store_status()  # Assuming this function exists in your RAG service

    return {
        "snowflake_connected": snowflake_connected,
        "llm_service_connected": bool(settings.GOOGLE_API_KEY), 
        "vector_store_connected": rag_status.get("status") == "healthy", 
        "active_warehouse": settings.SNOWFLAKE_WAREHOUSE
    }

@router.get("/info", response_model=SystemInfoResponse)
async def system_info():
    return {
        "app_name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": "development",
        "supported_tables": [
            "ORDER_REVIEWS_TRANSLATED_OLIST",
            "ORDER_STATUS_OLIST",
            "ORDER_ITEMS_OLIST",
            "ORDER_PAYMENTS_OLIST",
            "PRODUCTS_TRANSLATED_OLIST",
            "CATEGORY_TRANSLATION_OLIST",
            "CUSTOMERS_OLIST",
            "SELLER_DETAILS_OLIST",
            "GEOLOCATION_OLIST",
        ]
    }