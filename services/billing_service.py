import json
import os
from typing import Optional, Dict, Any, List
from datetime import datetime
from pydantic import BaseModel


def load_plan(plan_id: str) -> Optional[Dict[str, Any]]:
    """
    Load billing plan details by plan_id from billing_plans.json
    
    Args:
        plan_id (str): The unique identifier for the billing plan (e.g., "C-1001")
    
    Returns:
        Optional[Dict[str, Any]]: Plan details if found, None otherwise
        
    Example:
        >>> plan = load_plan("C-1001")
        >>> print(plan["customer_name"])  # "ACME Corp"
    """
    try:
        # Get the path to the data directory
        current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        billing_plans_path = os.path.join(current_dir, "data", "billing_plans.json")
        
        # Load billing plans data
        with open(billing_plans_path, "r", encoding="utf-8") as file:
            plans = json.load(file)
        
        # Search for the plan with matching plan_id
        for plan in plans:
            if plan.get("plan_id") == plan_id:
                return plan
        
        # Plan not found
        return None
        
    except FileNotFoundError:
        print(f"Error: billing_plans.json file not found at {billing_plans_path}")
        return None
    except json.JSONDecodeError:
        print("Error: Invalid JSON format in billing_plans.json")
        return None
    except Exception as e:
        print(f"Error loading plan {plan_id}: {str(e)}")
        return None


def get_all_plans() -> list:
    """
    Load all billing plans from billing_plans.json
    
    Returns:
        list: List of all billing plans, empty list if error occurs
    """
    try:
        current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        billing_plans_path = os.path.join(current_dir, "data", "billing_plans.json")
        
        with open(billing_plans_path, "r", encoding="utf-8") as file:
            plans = json.load(file)
        
        return plans
        
    except Exception as e:
        print(f"Error loading all plans: {str(e)}")
        return []


def get_plans_by_customer(customer_name: str) -> list:
    """
    Get all plans for a specific customer
    
    Args:
        customer_name (str): Name of the customer
    
    Returns:
        list: List of plans for the customer
    """
    all_plans = get_all_plans()
    customer_plans = [plan for plan in all_plans if plan.get("customer_name") == customer_name]
    return customer_plans


def query_invoices(filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """
    Filter invoices by plan, customer, date
    
    Args:
        filters (Optional[Dict[str, Any]]): Dictionary containing filter criteria
            Supported filters:
            - plan_id (str): Filter by specific plan ID
            - customer_name (str): Filter by customer name
            - date (str): Filter by specific date (YYYY-MM-DD) or date range
            - date_from (str): Filter invoices issued from this date (YYYY-MM-DD)
            - date_to (str): Filter invoices issued up to this date (YYYY-MM-DD)
    
    Returns:
        List[Dict[str, Any]]: List of invoices matching the filters
        
    Examples:
        >>> # Filter by plan
        >>> invoices = query_invoices({"plan_id": "C-1001"})
        
        >>> # Filter by customer
        >>> invoices = query_invoices({"customer_name": "ACME Corp"})
        
        >>> # Filter by date range
        >>> invoices = query_invoices({
        ...     "date_from": "2025-01-01",
        ...     "date_to": "2025-03-31"
        ... })
        
        >>> # Combined filters
        >>> invoices = query_invoices({
        ...     "plan_id": "C-1001",
        ...     "customer_name": "ACME Corp",
        ...     "date_from": "2025-01-01"
        ... })
    """
    try:
        # Load invoices data
        current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        invoices_path = os.path.join(current_dir, "data", "invoices.json")
        
        with open(invoices_path, "r", encoding="utf-8") as file:
            invoices = json.load(file)
        
        # If no filters provided, return all invoices
        if not filters:
            return invoices
        
        filtered_invoices = []
        
        for invoice in invoices:
            matches = True
            
            # Filter by plan_id
            if "plan_id" in filters and filters["plan_id"]:
                if invoice.get("plan_id") != filters["plan_id"]:
                    matches = False
                    continue
            
            # Filter by customer_name
            if "customer_name" in filters and filters["customer_name"]:
                if invoice.get("customer_name") != filters["customer_name"]:
                    matches = False
                    continue
            
            # Filter by date (exact date match)
            if "date" in filters and filters["date"]:
                if invoice.get("issue_date") != filters["date"]:
                    matches = False
                    continue
            
            # Filter by date range
            if "date_from" in filters or "date_to" in filters:
                issue_date = invoice.get("issue_date")
                if issue_date:
                    try:
                        invoice_date = datetime.strptime(issue_date, "%Y-%m-%d")
                        
                        if "date_from" in filters and filters["date_from"]:
                            from_date = datetime.strptime(filters["date_from"], "%Y-%m-%d")
                            if invoice_date < from_date:
                                matches = False
                                continue
                        
                        if "date_to" in filters and filters["date_to"]:
                            to_date = datetime.strptime(filters["date_to"], "%Y-%m-%d")
                            if invoice_date > to_date:
                                matches = False
                                continue
                    except ValueError:
                        # Skip invoice if date format is invalid
                        matches = False
                        continue
            
            # If all conditions match, add to results
            if matches:
                filtered_invoices.append(invoice)
        
        return filtered_invoices
        
    except FileNotFoundError:
        print(f"Error: invoices.json file not found at {invoices_path}")
        return []
    except json.JSONDecodeError:
        print("Error: Invalid JSON format in invoices.json")
        return []
    except Exception as e:
        print(f"Error querying invoices: {str(e)}")
        return []


def get_all_invoices() -> List[Dict[str, Any]]:
    """
    Get all invoices without any filters
    
    Returns:
        List[Dict[str, Any]]: List of all invoices
    """
    return query_invoices()

def get_invoices_by_plan(plan_id: str) -> List[Dict[str, Any]]:
    """
    Get all invoices for a specific plan
    
    Args:
        plan_id (str): The plan ID to filter by
    
    Returns:
        List[Dict[str, Any]]: List of invoices for the plan
    """
    return query_invoices({"plan_id": plan_id})


def get_invoices_by_customer(customer_name: str) -> List[Dict[str, Any]]:
    """
    Get all invoices for a specific customer
    
    Args:
        customer_name (str): The customer name to filter by
    
    Returns:
        List[Dict[str, Any]]: List of invoices for the customer
    """
    return query_invoices({"customer_name": customer_name})


def get_invoices_by_date_range(date_from: str, date_to: str) -> List[Dict[str, Any]]:
    """
    Get invoices within a date range
    
    Args:
        date_from (str): Start date (YYYY-MM-DD)
        date_to (str): End date (YYYY-MM-DD)
    
    Returns:
        List[Dict[str, Any]]: List of invoices within the date range
    """
    return query_invoices({"date_from": date_from, "date_to": date_to})


def fx_convert(amount: float, from_ccy: str, to_ccy: str, on_date: str) -> float:
    """
    Convert currency amount using exchange rates
    
    Args:
        amount (float): Amount to convert
        from_ccy (str): Source currency code (e.g., "EUR", "USD")
        to_ccy (str): Target currency code (e.g., "USD", "EUR")
        on_date (str): Date for conversion in YYYY-MM-DD format
    
    Returns:
        float: Converted amount in target currency
        
    Examples:
        >>> converted = fx_convert(25000.0, "EUR", "USD", "2025-09-12")
        >>> print(f"Converted amount: {converted}")  # 27000.0
    """
    try:
        # If same currency, no conversion needed
        if from_ccy == to_ccy:
            return amount
        
        # Load exchange rates data
        current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        rates_path = os.path.join(current_dir, "data", "exchange_rates.json")
        
        with open(rates_path, "r", encoding="utf-8") as file:
            exchange_rates = json.load(file)
        
        # Look for exchange rate
        for rate_entry in exchange_rates:
            entry_date = rate_entry.get("date")
            entry_from = rate_entry.get("from_currency")
            entry_to = rate_entry.get("to_currency")
            entry_rate = rate_entry.get("rate")
            
            # Direct conversion (from_ccy -> to_ccy)
            if (entry_from == from_ccy and 
                entry_to == to_ccy and 
                entry_date == on_date):
                return round(amount * entry_rate, 2)
            
            # Indirect conversion (to_ccy -> from_ccy, invert the rate)
            if (entry_from == to_ccy and 
                entry_to == from_ccy and 
                entry_date == on_date):
                return round(amount / entry_rate, 2)
        
        # If no exact match found, return original amount
        print(f"Warning: No exchange rate found for {from_ccy} to {to_ccy} on {on_date}")
        return amount
        
    except Exception as e:
        print(f"Error in currency conversion: {str(e)}")
        return amount


def get_credit_memos(filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """
    Load credit memos with optional filtering
    
    Args:
        filters (Optional[Dict[str, Any]]): Dictionary containing filter criteria
            Supported filters:
            - plan_id (str): Filter by specific plan ID
            - invoice_id (str): Filter by specific invoice ID
            - customer_name (str): Filter by customer name (requires plan lookup)
    
    Returns:
        List[Dict[str, Any]]: List of credit memos matching the filters
    """
    try:
        # Load credit memos data
        current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        credit_memos_path = os.path.join(current_dir, "data", "credit_memos.json")
        
        with open(credit_memos_path, "r", encoding="utf-8") as file:
            credit_memos = json.load(file)
        
        # If no filters provided, return all credit memos
        if not filters:
            return credit_memos
        
        filtered_memos = []
        
        for memo in credit_memos:
            matches = True
            
            # Filter by plan_id
            if "plan_id" in filters and filters["plan_id"]:
                if memo.get("plan_id") != filters["plan_id"]:
                    matches = False
                    continue
            
            # Filter by invoice_id
            if "invoice_id" in filters and filters["invoice_id"]:
                if memo.get("invoice_id") != filters["invoice_id"]:
                    matches = False
                    continue
            
            # If all conditions match, add to results
            if matches:
                filtered_memos.append(memo)
        
        return filtered_memos
        
    except FileNotFoundError:
        print(f"Error: credit_memos.json file not found")
        return []
    except json.JSONDecodeError:
        print("Error: Invalid JSON format in credit_memos.json")
        return []
    except Exception as e:
        print(f"Error loading credit memos: {str(e)}")
        return []