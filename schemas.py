from pydantic import BaseModel
from typing import List

class BranchCreate(BaseModel):
    name: str

class ProductCreate(BaseModel):
    sku: str
    name: str
    price: float

class InventoryUpdate(BaseModel):
    product_id: int
    branch_id: int
    quantity_to_add: int

class SaleItemCreate(BaseModel):
    product_id: int
    quantity: int

class ProductResponse(BaseModel):
    id: int
    sku: str
    product_name: str # Renamed
    price: float

    class Config:
        from_attributes = True

class SaleCreate(BaseModel):
    branch_id: int
    items: List[SaleItemCreate]

class SaleItemResponse(BaseModel):
    product_id: int
    quantity: int
    unit_price: float

    class Config:
        from_attributes = True

class BranchResponse(BaseModel):
    id: int
    name: str

    class Config:
        from_attributes = True

class SaleResponse(BaseModel):
    id: int
    total_amount: float
    timestamp: str
    items: List[SaleItemResponse]
    branch: BranchResponse

    class Config:
        from_attributes = True

class BranchRevenue(BaseModel):
    branch_id: int
    branch_name: str
    total_revenue: float

class TopProductResponse(BaseModel):
    product_id: int
    product_name: str # Renamed
    sku: str
    total_quantity: int