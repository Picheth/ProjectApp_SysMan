from typing import List, Optional
from fastapi import APIRouter, HTTPException, Depends, Security, status
from fastapi.security import APIKeyHeader
from sqlalchemy import func
from sqlalchemy.orm import Session
from sqlalchemy.orm import joinedload
from . import models, schemas, database
from .config import settings

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

def get_api_key(api_key: Optional[str] = Security(api_key_header)):
    if api_key == settings.api_key.get_secret_value():
        return api_key
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing API Key",
    )

router = APIRouter(dependencies=[Depends(get_api_key)])

@router.post("/products/", response_model=schemas.ProductResponse)
def create_product(product: schemas.ProductCreate, db: Session = Depends(database.get_db)):
    db_product = models.Product(sku=product.sku, product_name=product.name, price=product.price) # Map 'name' from schema to 'product_name' in model
    db.add(db_product)
    db.commit()
    db.refresh(db_product)
    return db_product

@router.post("/branches/", response_model=schemas.BranchResponse)
def create_branch(branch: schemas.BranchCreate, db: Session = Depends(database.get_db)):
    db_branch = models.Branch(**branch.model_dump())
    db.add(db_branch)
    db.commit()
    db.refresh(db_branch)
    return db_branch

@router.get("/products/search", response_model=List[schemas.ProductResponse])
def search_products(
    name: Optional[str] = None,
    sku: Optional[str] = None,
    db: Session = Depends(database.get_db)
):
    query = db.query(models.Product)
    if name:
        query = query.filter(models.Product.product_name.ilike(f"%{name}%"))
    if sku:
        query = query.filter(models.Product.sku == sku)
    return query.all()

@router.get("/products/top-selling", response_model=List[schemas.TopProductResponse])
def get_top_selling_products(limit: int = 5, db: Session = Depends(database.get_db)):
    results = db.query(
        models.Product.id.label("product_id"),
        models.Product.product_name.label("product_name"), # Renamed
        models.Product.sku.label("sku"),
        func.sum(models.SaleItem.quantity).label("total_quantity")
    ).join(models.SaleItem).group_by(
        models.Product.id, models.Product.name, models.Product.sku
    ).order_by(func.sum(models.SaleItem.quantity).desc()).limit(limit).all()
    return results

@router.post("/inventory/add", response_model=dict)
def add_inventory(stock: schemas.InventoryUpdate, db: Session = Depends(database.get_db)):
    inv = db.query(models.Inventory).filter(
        models.Inventory.product_id == stock.product_id, 
        models.Inventory.branch_id == stock.branch_id
    ).first()
    
    if inv:
        inv.quantity += stock.quantity_to_add
    else:
        inv = models.Inventory(product_id=stock.product_id, branch_id=stock.branch_id, quantity=stock.quantity_to_add)
        db.add(inv)
        
    db.commit()
    return {"message": "Stock updated successfully", "new_quantity": inv.quantity}

@router.get("/sales/search", response_model=List[schemas.SaleResponse])
def search_sales(
    branch_id: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(database.get_db)
):
    query = db.query(models.Sale).options(
        joinedload(models.Sale.branch),
        joinedload(models.Sale.items).joinedload(models.SaleItem.product)
    )
    if branch_id:
        query = query.filter(models.Sale.branch_id == branch_id)
    if start_date:
        query = query.filter(models.Sale.timestamp >= start_date)
    if end_date:
        query = query.filter(models.Sale.timestamp <= end_date)
    return query.offset(skip).limit(limit).all()

@router.get("/sales/revenue-summary", response_model=List[schemas.BranchRevenue])
def get_revenue_summary(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db: Session = Depends(database.get_db)
):
    query = db.query(
        models.Branch.id.label("branch_id"),
        models.Branch.name.label("branch_name"),
        func.sum(models.Sale.total_amount).label("total_revenue")
    ).join(models.Sale)

    if start_date:
        query = query.filter(models.Sale.timestamp >= start_date)
    if end_date:
        query = query.filter(models.Sale.timestamp <= end_date)

    return query.group_by(models.Branch.id, models.Branch.name).all()

@router.post("/sales/", response_model=dict)
def process_sale(sale: schemas.SaleCreate, db: Session = Depends(database.get_db)):
    total_amount = 0.0
    sale_items_to_create = []
    
    for item in sale.items:
        product = db.query(models.Product).filter(models.Product.id == item.product_id).first()
        if not product:
            raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")
            
        inv = db.query(models.Inventory).filter(
            models.Inventory.product_id == item.product_id,
            models.Inventory.branch_id == sale.branch_id
        ).first()
        
        if not inv or inv.quantity < item.quantity:
            raise HTTPException(
                status_code=400, 
                detail=f"Insufficient stock for {product.name} at this branch"
            )
        
        total_amount += (product.price * item.quantity)
        sale_items_to_create.append({
            "product_id": product.id,
            "quantity": item.quantity,
            "unit_price": product.price,
            "inventory_record": inv
        })

    db_sale = models.Sale(branch_id=sale.branch_id, total_amount=total_amount)
    db.add(db_sale)
    db.flush()

    for item_data in sale_items_to_create:
        item_data["inventory_record"].quantity -= item_data["quantity"]
        new_item = models.SaleItem(
            sale_id=db_sale.id,
            product_id=item_data["product_id"],
            quantity=item_data["quantity"],
            unit_price=item_data["unit_price"]
        )
        db.add(new_item)

    db.commit()
    return {"message": "Sale completed", "sale_id": db_sale.id, "total_charged": total_amount}