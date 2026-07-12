from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from typing import List, Dict, Any

from app.database import get_db
from app.auth import RoleGuard
from app.models import Asset, User, MaintenanceRequest, Allocation

router = APIRouter(prefix="/api/reports/ai-insights", tags=["AI Prevention Insights"])

@router.get("")
def get_ai_insights(
    db: Session = Depends(get_db),
    current_user: User = Depends(RoleGuard(allowed_roles=["employee", "department_head", "asset_manager", "admin"]))
) -> Dict[str, Any]:
    
    # 1. Gather stats
    total_assets = db.query(Asset).count()
    idle_assets_count = db.query(Asset).filter(Asset.status == "Available").count()
    maintenance_count = db.query(MaintenanceRequest).count()
    
    # Calculate average health score
    assets = db.query(Asset).all()
    avg_health = 100
    if assets:
        avg_health = round(sum(a.health_score for a in assets) / len(assets))

    # Compile natural language insights
    recommendations = []
    risk_level = "Low"
    risk_color = "green"

    # Analyze health score
    if avg_health < 80:
        risk_level = "High Risk"
        risk_color = "red"
        recommendations.append({
            "category": "Hardware Health",
            "impact": "High Failure Chance",
            "text": "Average device fleet health has fallen below 80%. Immediate cycle checkups recommended to avoid operational delays."
        })
    else:
        recommendations.append({
            "category": "Hardware Health",
            "impact": "Optimal Lifespan",
            "text": "Device fleet health is excellent. Ensure scheduled quarterly diagnostic checks remain active."
        })

    # Analyze idle assets
    idle_ratio = (idle_assets_count / total_assets) if total_assets > 0 else 0
    if idle_ratio > 0.40:
        recommendations.append({
            "category": "Resource Allocation",
            "impact": "Capital Inefficiency",
            "text": f"Warning: {round(idle_ratio * 100)}% of registered hardware units are currently idle. Reallocate budgets or transfer stock to active departments."
        })

    # Analyze maintenance ticket priority spikes
    high_priority_repairs = db.query(MaintenanceRequest).filter(
        MaintenanceRequest.priority == "High",
        MaintenanceRequest.status != "Resolved"
    ).count()
    if high_priority_repairs > 0:
        risk_level = "Needs Monitoring"
        risk_color = "orange"
        recommendations.append({
            "category": "Incident Prevention",
            "impact": "Downtime Threat",
            "text": f"Spike detected: {high_priority_repairs} unresolved high-priority repair tickets exist. Assign technical partners immediately to prevent user downtime."
        })

    # Expiring warranties check
    expiring_soon = 0
    now = datetime.utcnow()
    thirty_days_later = now + timedelta(days=30)
    for a in assets:
        if a.warranty_end and now <= a.warranty_end <= thirty_days_later:
            expiring_soon += 1
            
    if expiring_soon > 0:
        recommendations.append({
            "category": "Warranty Renewal",
            "impact": "Compliance Coverage",
            "text": f"Action Required: {expiring_soon} warranties expire within 30 days. Contact service provider partners for renewal AMC negotiations."
        })

    return {
        "health_score": avg_health,
        "risk_level": risk_level,
        "risk_color": risk_color,
        "recommendations": recommendations,
        "generated_at": datetime.utcnow().isoformat()
    }
