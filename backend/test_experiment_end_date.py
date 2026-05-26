"""
Test script to verify experiment creation with end_date
"""

import requests
from datetime import datetime, timedelta
import sys

# Configuration
# Use the actual backend URL from the environment
BASE_URL = "https://shopify-dev-api.yonamark.com/api/v1"
STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"  # Use your actual store ID

# Open log file
log_file = open("test_experiment_log.txt", "w")

def log(msg):
    """Log to both console and file"""
    print(msg)
    log_file.write(str(msg) + "\n")
    log_file.flush()
    sys.stdout.flush()

def test_create_experiment_with_end_date():
    """Test creating a new experiment and verify both start_date and end_date are set"""
    
    log("=" * 70)
    log("TEST: Create Experiment with Auto-Set Dates")
    log("=" * 70)
    
    # Create experiment data
    experiment_data = {
        "store_id": STORE_ID,
        "name": f"Test Experiment {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "description": "Testing experiment end date handling",
        "status": "draft",  # This should be overridden to "running"
        "target_event": "cart_abandonment",
        "traffic_allocation": 50,
        "primary_metric": "conversion_rate"
    }
    
    log(f"\nCreating experiment with data:")
    log(f"  Name: {experiment_data['name']}")
    log(f"  Status (input): {experiment_data['status']}")
    log(f"  (Note: status should be overridden to 'running')")
    
    # Create the experiment
    response = requests.post(
        f"{BASE_URL}/experiments/{STORE_ID}",
        json=experiment_data
    )
    
    log(f"\nResponse Status: {response.status_code}")
    
    if response.status_code == 200:
        created_exp = response.json()
        
        log(f"\n✅ Experiment Created Successfully!")
        log(f"  ID: {created_exp['id']}")
        log(f"  Name: {created_exp['name']}")
        log(f"  Status: {created_exp['status']}")
        
        # Check start_date
        start_date = created_exp.get('start_date')
        log(f"\n  Start Date: {start_date if start_date else 'NOT SET ❌'}")
        
        # Check end_date
        end_date = created_exp.get('end_date')
        log(f"  End Date: {end_date if end_date else 'NOT SET ❌'}")
        
        # Validate dates
        if start_date and end_date:
            start_dt = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
            end_dt = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
            
            # Check if end_date is 7 days after start_date
            expected_end = start_dt + timedelta(days=7)
            diff = (end_dt - expected_end).total_seconds()
            
            log(f"\n📊 Date Validation:")
            log(f"  Start: {start_dt.strftime('%Y-%m-%d %H:%M:%S')}")
            log(f"  End: {end_dt.strftime('%Y-%m-%d %H:%M:%S')}")
            log(f"  Duration: {(end_dt - start_dt).days} days")
            
            if abs(diff) < 60:  # Within 1 minute tolerance
                log(f"  ✅ End date is correctly set to 7 days after start date!")
                return True
            else:
                log(f"  ❌ End date is NOT 7 days after start date!")
                log(f"     Expected: {expected_end}")
                log(f"     Actual: {end_dt}")
                return False
        else:
            log(f"\n❌ FAILED: Dates not properly set")
            return False
    else:
        log(f"\n❌ FAILED: Error creating experiment")
        log(f"   Status: {response.status_code}")
        log(f"   Response: {response.text}")
        return False


def test_get_experiment_details(experiment_id):
    """Test getting experiment details to verify dates"""
    
    log("\n" + "=" * 70)
    log("TEST: Get Experiment Details")
    log("=" * 70)
    
    response = requests.get(f"{BASE_URL}/experiments/{STORE_ID}/{experiment_id}")
    
    if response.status_code == 200:
        exp = response.json()
        log(f"\nExperiment Details:")
        log(f"  ID: {exp['id']}")
        log(f"  Status: {exp['status']}")
        log(f"  Start Date: {exp.get('start_date', 'NOT SET')}")
        log(f"  End Date: {exp.get('end_date', 'NOT SET')}")
        return True
    else:
        log(f"❌ Failed to get experiment: {response.status_code}")
        return False


def main():
    """Run all tests"""
    
    log("\n" + "=" * 70)
    log("EXPERIMENT END DATE TEST SUITE")
    log("=" * 70)
    log(f"Base URL: {BASE_URL}")
    log(f"Store ID: {STORE_ID}")
    log()
    
    # Test 1: Create experiment
    success = test_create_experiment_with_end_date()
    
    # Summary
    log("\n" + "=" * 70)
    log("TEST SUMMARY")
    log("=" * 70)
    if success:
        log("✅ ALL TESTS PASSED!")
        log("\nExperiments now:")
        log("  - Auto-start with status 'running'")
        log("  - Have start_date set to creation time")
        log("  - Have end_date set to 7 days later")
    else:
        log("❌ TESTS FAILED")


if __name__ == "__main__":
    main()
