import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .main import app
from .database import Base, get_db
from .routers import get_api_key
from .config import settings
from . import models

# Use an in-memory SQLite database for testing
DATABASE_URL = os.environ.get("DATABASE_URL")
worker_id = os.environ.get("PYTEST_XDIST_WORKER")

if DATABASE_URL:
    SQLALCHEMY_DATABASE_URL = DATABASE_URL
elif worker_id:
    SQLALCHEMY_DATABASE_URL = f"sqlite:///./test_{worker_id}.db"
else:
    SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db" # Using a file-based for easier inspection if needed, but can be :memory:

connect_args = {}
if SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args=connect_args
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

@pytest.fixture(name="db_session")
def db_session_fixture():
    """
    Provides a clean database session for each test.
    Creates tables before each test and drops them after.
    """
    Base.metadata.create_all(bind=engine)  # Create tables
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine) # Drop tables

@pytest.fixture(name="client")
def client_fixture(db_session):
    """
    Provides a TestClient for the FastAPI application with an overridden database dependency.
    """
    def override_get_db():
        try:
            yield db_session
        finally:
            db_session.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_api_key] = lambda: "test-bypass-key"
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear() # Clear overrides after test

# --- Test Functions ---

def test_create_product(client: TestClient):
    response = client.post(
        "/products/",
        json={"sku": "TEST-PROD-001", "name": "Test Product", "price": 10.99}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Test Product"
    assert data["sku"] == "TEST-PROD-001"
    assert data["price"] == 10.99
    assert "id" in data

def test_create_branch(client: TestClient):
    response = client.post(
        "/branches/",
        json={"name": "Test Branch"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Test Branch"
    assert "id" in data

def test_add_inventory(client: TestClient):
    # First, create a product and a branch
    product_res = client.post("/products/", json={"sku": "INV-PROD-001", "name": "Inventory Item", "price": 5.00})
    branch_res = client.post("/branches/", json={"name": "Warehouse"})
    
    product_id = product_res.json()["id"]
    branch_id = branch_res.json()["id"]

    response = client.post(
        "/inventory/add",
        json={"product_id": product_id, "branch_id": branch_id, "quantity_to_add": 50}
    )
    assert response.status_code == 200
    assert response.json()["message"] == "Stock updated successfully"
    assert response.json()["new_quantity"] == 50

    # Test adding more to existing inventory
    response = client.post(
        "/inventory/add",
        json={"product_id": product_id, "branch_id": branch_id, "quantity_to_add": 25}
    )
    assert response.status_code == 200
    assert response.json()["new_quantity"] == 75

def test_process_sale(client: TestClient):
    # Setup: product, branch, and inventory
    product_res = client.post("/products/", json={"sku": "SALE-PROD-001", "name": "Sale Item", "price": 20.00})
    branch_res = client.post("/branches/", json={"name": "Sales Branch"})
    product_id = product_res.json()["id"]
    branch_id = branch_res.json()["id"]
    client.post("/inventory/add", json={"product_id": product_id, "branch_id": branch_id, "quantity_to_add": 10})

    response = client.post(
        "/sales/",
        json={
            "branch_id": branch_id,
            "items": [{"product_id": product_id, "quantity": 3}]
        }
    )
    assert response.status_code == 200
    assert response.json()["message"] == "Sale completed"
    assert response.json()["total_charged"] == 60.0 # 3 * 20.00

    # Test insufficient stock
    response = client.post(
        "/sales/",
        json={
            "branch_id": branch_id,
            "items": [{"product_id": product_id, "quantity": 100}] # More than available
        }
    )
    assert response.status_code == 400
    assert "Insufficient stock" in response.json()["detail"]

def test_search_products(client: TestClient):
    client.post("/products/", json={"sku": "SEARCH-A", "name": "Apple", "price": 1.0})
    client.post("/products/", json={"sku": "SEARCH-B", "name": "Banana", "price": 2.0})
    client.post("/products/", json={"sku": "SEARCH-C", "name": "Carrot", "price": 3.0})

    response = client.get("/products/search?name=app")
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["name"] == "Apple"

    response = client.get("/products/search?sku=SEARCH-B")
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["name"] == "Banana"

    response = client.get("/products/search?name=a&sku=SEARCH-C") # Should return Carrot
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["name"] == "Carrot"

def test_search_sales_and_revenue_summary(client: TestClient):
    # Setup: Create multiple branches, products, inventory, and sales
    branch1_res = client.post("/branches/", json={"name": "Branch One"})
    branch2_res = client.post("/branches/", json={"name": "Branch Two"})
    product1_res = client.post("/products/", json={"sku": "P1", "name": "Product 1", "price": 10.0})
    product2_res = client.post("/products/", json={"sku": "P2", "name": "Product 2", "price": 5.0})

    branch1_id = branch1_res.json()["id"]
    branch2_id = branch2_res.json()["id"]
    product1_id = product1_res.json()["id"]
    product2_id = product2_res.json()["id"]

    client.post("/inventory/add", json={"product_id": product1_id, "branch_id": branch1_id, "quantity_to_add": 10})
    client.post("/inventory/add", json={"product_id": product2_id, "branch_id": branch2_id, "quantity_to_add": 20})

    # Sale 1: Branch One, Product 1 (2 units)
    client.post("/sales/", json={"branch_id": branch1_id, "items": [{"product_id": product1_id, "quantity": 2}]}) # Total 20.0
    # Sale 2: Branch Two, Product 2 (5 units)
    client.post("/sales/", json={"branch_id": branch2_id, "items": [{"product_id": product2_id, "quantity": 5}]}) # Total 25.0

    # Test search sales by branch
    sales_branch1 = client.get(f"/sales/search?branch_id={branch1_id}")
    assert sales_branch1.status_code == 200
    assert len(sales_branch1.json()) == 1
    assert sales_branch1.json()[0]["branch"]["name"] == "Branch One"

    # Test revenue summary
    revenue_summary = client.get("/sales/revenue-summary")
    assert revenue_summary.status_code == 200
    assert len(revenue_summary.json()) == 2
    
    branch1_revenue = next((item for item in revenue_summary.json() if item["branch_id"] == branch1_id), None)
    assert branch1_revenue["total_revenue"] == 20.0

    branch2_revenue = next((item for item in revenue_summary.json() if item["branch_id"] == branch2_id), None)
    assert branch2_revenue["total_revenue"] == 25.0

def test_get_top_selling_products(client: TestClient):
    # Setup: Create products, branches, inventory, and sales to make some products top-selling
    branch_res = client.post("/branches/", json={"name": "Top Seller Branch"})
    branch_id = branch_res.json()["id"]

    prod_a_res = client.post("/products/", json={"sku": "TS-A", "name": "Top Seller A", "price": 10.0})
    prod_b_res = client.post("/products/", json={"sku": "TS-B", "name": "Top Seller B", "price": 20.0})
    prod_c_res = client.post("/products/", json={"sku": "TS-C", "name": "Top Seller C", "price": 30.0})

    prod_a_id = prod_a_res.json()["id"]
    prod_b_id = prod_b_res.json()["id"]
    prod_c_id = prod_c_res.json()["id"]

    client.post("/inventory/add", json={"product_id": prod_a_id, "branch_id": branch_id, "quantity_to_add": 100})
    client.post("/inventory/add", json={"product_id": prod_b_id, "branch_id": branch_id, "quantity_to_add": 100})
    client.post("/inventory/add", json={"product_id": prod_c_id, "branch_id": branch_id, "quantity_to_add": 100})

    # Sales: Product A (10 units), Product B (5 units), Product C (2 units)
    client.post("/sales/", json={"branch_id": branch_id, "items": [{"product_id": prod_a_id, "quantity": 10}]})
    client.post("/sales/", json={"branch_id": branch_id, "items": [{"product_id": prod_b_id, "quantity": 5}]})
    client.post("/sales/", json={"branch_id": branch_id, "items": [{"product_id": prod_c_id, "quantity": 2}]})

    response = client.get("/products/top-selling?limit=2")
    assert response.status_code == 200
    top_products = response.json()
    assert len(top_products) == 2
    assert top_products[0]["name"] == "Top Seller A"
    assert top_products[0]["total_quantity"] == 10
    assert top_products[1]["name"] == "Top Seller B"
    assert top_products[1]["total_quantity"] == 5

def test_api_key_security(client: TestClient):
    """
    Specifically tests the security dependency by removing the global test bypass.
    """
    # 1. Remove the global bypass for this specific test
    # This forces FastAPI to use the real get_api_key logic in routers.py
    if get_api_key in app.dependency_overrides:
        del app.dependency_overrides[get_api_key]

    try:
        # 2. Test Missing Header
        # Should return 401 because the header is missing
        response = client.get("/branches/")
        assert response.status_code == 401
        assert response.json()["detail"] == "Invalid or missing API Key"

        # 3. Test Invalid Key
        # Should return 401 because the key doesn't match the one in .env/settings
        response = client.get("/branches/", headers={"X-API-Key": "wrong-and-invalid-key"})
        assert response.status_code == 401
        assert response.json()["detail"] == "Invalid or missing API Key"

        # 4. Test Valid Key (Real Check)
        # Should return 200 (Success) because we are using the actual secret from config
        real_key = settings.api_key.get_secret_value()
        response = client.get("/branches/", headers={"X-API-Key": real_key})
        assert response.status_code == 200
    finally:
        # Restore the bypass so we don't break other tests in the same session
        app.dependency_overrides[get_api_key] = lambda: "test-bypass-key"