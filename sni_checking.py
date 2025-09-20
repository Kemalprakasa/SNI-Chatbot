# tools/sni_checking.py
import json
from pydantic import BaseModel, Field
from typing import Type, List, Dict, Optional
from collections import Counter
from datetime import datetime, timedelta

class CekSNIInput(BaseModel):
    tool_input: str = Field(description="berikan input empty string")
    tire_id: Optional[str] = Field(description="ID ban spesifik untuk dicek (opsional)", default=None)
    limit: int = Field(description="jumlah data ban yang ingin ditampilkan", default=10)

class AnalisisSNIInput(BaseModel):
    tool_input: str = Field(description="berikan input empty string")
    analysis_type: str = Field(description="tipe analisis: expiring/expired/status/brand/category")
    days_ahead: int = Field(description="untuk expiring analysis, berapa hari ke depan", default=90)

class CekComplianceInput(BaseModel):
    tool_input: str = Field(description="berikan input empty string")
    brand: Optional[str] = Field(description="filter berdasarkan brand tertentu", default=None)

class CekSNI():
    def __init__(self, company_id: Optional[str] = None):
        self.company_id = company_id
    
    name: str = "cek_sni"
    description: str = "Tools untuk melihat status sertifikat SNI ban dalam inventory"
    args_schema: Type[BaseModel] = CekSNIInput
    
    def get_tire_inventory(self):
        try:
            with open('data/tire_inventory.json', 'r') as file:
                tire_data = json.load(file)
                return tire_data.get('tire_inventory', [])
        except FileNotFoundError:
            return []
    
    def run(self, tool_input: str = "", tire_id: Optional[str] = None, limit: int = 10):
        inventory = self.get_tire_inventory()
        
        if tire_id:
            tire = next((item for item in inventory if item["id"] == tire_id), None)
            if tire:
                return {
                    'status': 'success',
                    'tire_data': tire,
                    'message': f'Data SNI untuk ban {tire["brand"]} {tire["model"]} ditemukan'
                }
            else:
                return {
                    'status': 'error',
                    'message': f'Ban dengan ID {tire_id} tidak ditemukan'
                }
        
        # Sort by expiry date (soonest first) - without modifying original data
        inventory_sorted = sorted(inventory, key=lambda x: datetime.strptime(x['sni_certification']['expiry_date'], '%Y-%m-%d'))
        
        return {
            'status': 'success',
            'inventory': inventory_sorted[:limit],
            'total_items': len(inventory),
            'message': f'Menampilkan {min(limit, len(inventory))} data ban dari total {len(inventory)} item'
        }

class AnalisisSNI():
    def __init__(self, company_id: Optional[str] = None):
        self.company_id = company_id

    name: str = "analisis_sni"
    description: str = "Tools untuk menganalisis status dan pola sertifikat SNI"
    args_schema: Type[BaseModel] = AnalisisSNIInput
    
    def get_tire_inventory(self):
        try:
            with open('data/tire_inventory.json', 'r') as file:
                tire_data = json.load(file)
                return tire_data.get('tire_inventory', [])
        except FileNotFoundError:
            return []
    
    def analyze_expiring(self, inventory: List[Dict], days_ahead: int = 90):
        today = datetime.now()
        cutoff_date = today + timedelta(days=days_ahead)
        
        expiring_tires = []
        for tire in inventory:
            expiry_date = datetime.strptime(tire['sni_certification']['expiry_date'], '%Y-%m-%d')
            days_until_expiry = (expiry_date - today).days
            
            if 0 <= days_until_expiry <= days_ahead:
                expiring_tires.append({
                    'tire_info': {
                        'id': tire['id'],
                        'brand': tire['brand'],
                        'model': tire['model'],
                        'size': tire['size'],
                        'stock': tire['stock']
                    },
                    'sni_info': tire['sni_certification'],
                    'days_until_expiry': days_until_expiry,
                    'risk_level': 'high' if days_until_expiry < 30 else 'medium' if days_until_expiry < 60 else 'low'
                })
        
        return sorted(expiring_tires, key=lambda x: x['days_until_expiry'])
    
    def analyze_expired(self, inventory: List[Dict]):
        today = datetime.now()
        expired_tires = []
        
        for tire in inventory:
            expiry_date = datetime.strptime(tire['sni_certification']['expiry_date'], '%Y-%m-%d')
            if expiry_date < today or tire['sni_certification']['status'] == 'expired':
                days_expired = (today - expiry_date).days
                expired_tires.append({
                    'tire_info': {
                        'id': tire['id'],
                        'brand': tire['brand'],
                        'model': tire['model'],
                        'size': tire['size'],
                        'stock': tire['stock']
                    },
                    'sni_info': tire['sni_certification'],
                    'days_expired': days_expired
                })
        
        return sorted(expired_tires, key=lambda x: x['days_expired'], reverse=True)
    
    def analyze_status(self, inventory: List[Dict]):
        status_count = Counter(tire['sni_certification']['status'] for tire in inventory)
        status_details = {}
        
        for status in status_count:
            status_tires = [tire for tire in inventory if tire['sni_certification']['status'] == status]
            total_stock = sum(tire['stock'] for tire in status_tires)
            status_details[status] = {
                'count': status_count[status],
                'total_stock': total_stock,
                'tires': [{'id': t['id'], 'brand': t['brand'], 'model': t['model'], 'stock': t['stock']} 
                         for t in status_tires]
            }
        
        return status_details
    
    def analyze_brand(self, inventory: List[Dict]):
        brand_analysis = {}
        
        for tire in inventory:
            brand = tire['brand']
            if brand not in brand_analysis:
                brand_analysis[brand] = {
                    'total_products': 0,
                    'total_stock': 0,
                    'status_breakdown': Counter(),
                    'expiring_soon': 0
                }
            
            brand_analysis[brand]['total_products'] += 1
            brand_analysis[brand]['total_stock'] += tire['stock']
            brand_analysis[brand]['status_breakdown'][tire['sni_certification']['status']] += 1
            
            # Check if expiring in 60 days
            expiry_date = datetime.strptime(tire['sni_certification']['expiry_date'], '%Y-%m-%d')
            days_until_expiry = (expiry_date - datetime.now()).days
            if 0 <= days_until_expiry <= 60:
                brand_analysis[brand]['expiring_soon'] += 1
        
        return brand_analysis
    
    def analyze_category(self, inventory: List[Dict]):
        category_analysis = {}
        
        for tire in inventory:
            category = tire['type']
            if category not in category_analysis:
                category_analysis[category] = {
                    'total_products': 0,
                    'total_stock': 0,
                    'status_breakdown': Counter(),
                    'brands': set()
                }
            
            category_analysis[category]['total_products'] += 1
            category_analysis[category]['total_stock'] += tire['stock']
            category_analysis[category]['status_breakdown'][tire['sni_certification']['status']] += 1
            category_analysis[category]['brands'].add(tire['brand'])
        
        # Convert sets to lists for JSON serialization
        for category in category_analysis:
            category_analysis[category]['brands'] = list(category_analysis[category]['brands'])
        
        return category_analysis
    
    def run(self, tool_input: str, analysis_type: str = "status", days_ahead: int = 90):
        inventory = self.get_tire_inventory()
        
        if not inventory:
            return {
                'status': 'error',
                'message': 'Data inventory ban tidak ditemukan'
            }
        
        if analysis_type == "expiring":
            analysis = self.analyze_expiring(inventory, days_ahead)
            return {
                'status': 'success',
                'type': 'expiring_analysis',
                'data': analysis,
                'summary': f'Ditemukan {len(analysis)} ban dengan SNI akan expire dalam {days_ahead} hari',
                'message': 'Berikut analisis ban yang sertifikat SNI-nya akan segera expire'
            }
        
        elif analysis_type == "expired":
            analysis = self.analyze_expired(inventory)
            return {
                'status': 'success',
                'type': 'expired_analysis',
                'data': analysis,
                'summary': f'Ditemukan {len(analysis)} ban dengan SNI sudah expired',
                'message': 'Berikut ban yang sertifikat SNI-nya sudah expired'
            }
        
        elif analysis_type == "status":
            analysis = self.analyze_status(inventory)
            return {
                'status': 'success',
                'type': 'status_analysis',
                'data': analysis,
                'message': 'Berikut breakdown status sertifikat SNI'
            }
        
        elif analysis_type == "brand":
            analysis = self.analyze_brand(inventory)
            return {
                'status': 'success',
                'type': 'brand_analysis',
                'data': analysis,
                'message': 'Berikut analisis sertifikat SNI berdasarkan brand'
            }
        
        elif analysis_type == "category":
            analysis = self.analyze_category(inventory)
            return {
                'status': 'success',
                'type': 'category_analysis',
                'data': analysis,
                'message': 'Berikut analisis sertifikat SNI berdasarkan kategori ban'
            }
        
        return {
            'status': 'error',
            'message': 'Tipe analisis tidak valid. Gunakan: expiring/expired/status/brand/category'
        }

class AnalisisCompliance():
    def __init__(self, company_id: Optional[str] = None):
        self.company_id = company_id
    
    name: str = "analisis_compliance"
    description: str = "Tools untuk menganalisis kepatuhan SNI dan memberikan rekomendasi"
    args_schema: Type[BaseModel] = CekComplianceInput
    
    def get_tire_inventory(self):
        try:
            with open('data/tire_inventory.json', 'r') as file:
                tire_data = json.load(file)
                return tire_data.get('tire_inventory', [])
        except FileNotFoundError:
            return []
    
    def calculate_compliance_score(self, inventory: List[Dict]):
        total_products = len(inventory)
        if total_products == 0:
            return 0
        
        active_count = sum(1 for tire in inventory if tire['sni_certification']['status'] == 'active')
        pending_count = sum(1 for tire in inventory if tire['sni_certification']['status'] == 'pending_renewal')
        
        # Active = 100%, Pending = 80%, Others = 0%
        score = ((active_count * 100) + (pending_count * 80)) / total_products
        return round(score, 2)
    
    def generate_recommendations(self, inventory: List[Dict]):
        today = datetime.now()
        recommendations = []
        
        # Check for expiring certificates
        expiring_soon = []
        expired = []
        
        for tire in inventory:
            expiry_date = datetime.strptime(tire['sni_certification']['expiry_date'], '%Y-%m-%d')
            days_until_expiry = (expiry_date - today).days
            
            if days_until_expiry < 0:
                expired.append(tire)
            elif days_until_expiry <= 30:
                expiring_soon.append(tire)
        
        if expired:
            recommendations.append({
                'priority': 'critical',
                'type': 'expired_certificates',
                'count': len(expired),
                'message': f'URGENT: {len(expired)} ban memiliki sertifikat SNI yang sudah expired. Segera hentikan penjualan dan perpanjang sertifikat.',
                'action': 'Hentikan penjualan dan perpanjang sertifikat SNI'
            })
        
        if expiring_soon:
            recommendations.append({
                'priority': 'high',
                'type': 'expiring_certificates',
                'count': len(expiring_soon),
                'message': f'{len(expiring_soon)} ban memiliki sertifikat SNI yang akan expire dalam 30 hari. Segera proses perpanjangan.',
                'action': 'Segera ajukan perpanjangan sertifikat SNI'
            })
        
        # Check stock levels for expired/expiring products
        high_stock_expired = [tire for tire in expired if tire['stock'] > 100]
        if high_stock_expired:
            recommendations.append({
                'priority': 'high',
                'type': 'high_stock_expired',
                'count': len(high_stock_expired),
                'message': f'{len(high_stock_expired)} ban dengan stok tinggi memiliki SNI expired. Pertimbangkan return ke supplier atau diskon clearance.',
                'action': 'Evaluasi opsi return atau clearance sale'
            })
        
        return recommendations
    
    def run(self, tool_input: str, brand: Optional[str] = None):
        inventory = self.get_tire_inventory()
        
        if brand:
            inventory = [tire for tire in inventory if tire['brand'].lower() == brand.lower()]
            if not inventory:
                return {
                    'status': 'error',
                    'message': f'Tidak ditemukan ban dengan brand {brand}'
                }
        
        compliance_score = self.calculate_compliance_score(inventory)
        recommendations = self.generate_recommendations(inventory)
        
        # Status breakdown
        status_summary = Counter(tire['sni_certification']['status'] for tire in inventory)
        
        # Risk assessment
        risk_level = 'low'
        if compliance_score < 70:
            risk_level = 'high'
        elif compliance_score < 85:
            risk_level = 'medium'
        
        return {
            'status': 'success',
            'compliance_score': compliance_score,
            'risk_level': risk_level,
            'status_summary': dict(status_summary),
            'recommendations': recommendations,
            'total_products': len(inventory),
            'message': f'Skor compliance SNI: {compliance_score}% (Risk Level: {risk_level.upper()})'
        }