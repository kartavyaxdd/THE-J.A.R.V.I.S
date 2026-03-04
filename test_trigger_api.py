#!/usr/bin/env python3
"""Test script for Trigger Engine API"""
import requests
import json

BASE_URL = "http://localhost:8000"

def test_create_trigger():
    """Test creating a trigger"""
    url = f"{BASE_URL}/triggers"
    
    trigger_data = {
        "name": "Morning Report",
        "description": "Send daily morning briefing",
        "enabled": True,
        "sources": [
            {"type": "schedule", "cron": "0 8 * * *", "natural_time": "every day at 8am"}
        ],
        "conditions": [],
        "actions": [
            {"type": "notification", "params": {"message": "Good morning! Here's your daily summary.", "channels": ["telegram"]}},
            {"type": "log", "params": {"message": "Morning report triggered"}}
        ],
        "cooldown_seconds": 60,
        "max_executions_per_hour": 1,
        "quiet_hours": None
    }
    
    response = requests.post(url, json=trigger_data)
    print(f"Create trigger: {response.status_code}")
    if response.ok:
        data = response.json()
        print(f"  Trigger ID: {data['trigger']['id']}")
        return data['trigger']['id']
    else:
        print(f"  Error: {response.text}")
        return None

def test_list_triggers():
    """Test listing triggers"""
    url = f"{BASE_URL}/triggers"
    response = requests.get(url)
    print(f"\nList triggers: {response.status_code}")
    if response.ok:
        data = response.json()
        triggers = data.get('triggers', [])
        print(f"  Total triggers: {len(triggers)}")
        for t in triggers:
            status = "ON" if t['enabled'] else "OFF"
            print(f"  [{status}] {t['name']} ({t['id']})")
    else:
        print(f"  Error: {response.text}")

def test_get_trigger(trigger_id):
    """Test getting a specific trigger"""
    url = f"{BASE_URL}/triggers/{trigger_id}"
    response = requests.get(url)
    print(f"\nGet trigger {trigger_id}: {response.status_code}")
    if response.ok:
        data = response.json()
        t = data['trigger']
        print(f"  Name: {t['name']}")
        print(f"  Status: {t['status']}")
        print(f"  Sources: {t['sources']}")
        print(f"  Actions: {t['actions']}")
    else:
        print(f"  Error: {response.text}")

def test_manual_trigger(trigger_id):
    """Test manually executing a trigger"""
    url = f"{BASE_URL}/triggers/{trigger_id}/trigger"
    response = requests.post(url, json={"test": True})
    print(f"\nManual trigger {trigger_id}: {response.status_code}")
    print(f"  Response: {response.json()}")

def test_disable_trigger(trigger_id):
    """Test disabling a trigger"""
    url = f"{BASE_URL}/triggers/{trigger_id}/disable"
    response = requests.post(url)
    print(f"\nDisable trigger {trigger_id}: {response.status_code}")
    print(f"  Response: {response.json()}")

def test_enable_trigger(trigger_id):
    """Test enabling a trigger"""
    url = f"{BASE_URL}/triggers/{trigger_id}/enable"
    response = requests.post(url)
    print(f"\nEnable trigger {trigger_id}: {response.status_code}")
    print(f"  Response: {response.json()}")

def test_delete_trigger(trigger_id):
    """Test deleting a trigger"""
    url = f"{BASE_URL}/triggers/{trigger_id}"
    response = requests.delete(url)
    print(f"\nDelete trigger {trigger_id}: {response.status_code}")
    print(f"  Response: {response.json()}")

def test_list_events():
    """Test listing available events"""
    url = f"{BASE_URL}/triggers/events"
    response = requests.get(url)
    print(f"\nList events: {response.status_code}")
    if response.ok:
        data = response.json()
        print(f"  Available events: {', '.join(data['events'][:5])}, ...")

def test_trigger_history():
    """Test getting trigger history"""
    url = f"{BASE_URL}/triggers/history?limit=10"
    response = requests.get(url)
    print(f"\nTrigger history: {response.status_code}")
    if response.ok:
        data = response.json()
        history = data.get('history', [])
        print(f"  Total executions: {len(history)}")
        for h in history[:3]:
            print(f"  - {h['trigger_name']} at {h['timestamp']} ({'OK' if h['success'] else 'FAIL'})")

def test_create_from_nl():
    """Test creating trigger from natural language"""
    url = f"{BASE_URL}/triggers/from-natural-language"
    data = {"text": "Every morning at 9am, send me a reminder to check emails"}
    response = requests.post(url, json=data)
    print(f"\nCreate from NL: {response.status_code}")
    if response.ok:
        result = response.json()
        print(f"  Created: {result['trigger']['name']}")
        print(f"  ID: {result['trigger']['id']}")
        return result['trigger']['id']
    else:
        print(f"  Error: {response.text}")
        return None

def test_webhook_trigger(webhook_path="/github/push"):
    """Test webhook trigger"""
    url = f"{BASE_URL}/triggers/webhook{webhook_path}"
    payload = {
        "event": "push",
        "repository": "my-repo",
        "ref": "refs/heads/main",
        "commits": [{"message": "Test commit"}]
    }
    response = requests.post(url, json=payload)
    print(f"\nWebhook trigger {webhook_path}: {response.status_code}")
    print(f"  Response: {response.json()}")

if __name__ == "__main__":
    print("=" * 60)
    print("Trigger Engine API Test Suite")
    print("=" * 60)
    
    try:
        # Test listing (should work even if empty)
        test_list_triggers()
        test_list_events()
        test_trigger_history()
        
        # Create a trigger
        print("\n" + "-" * 40)
        print("Creating triggers...")
        print("-" * 40)
        
        trigger_id = test_create_trigger()
        
        if trigger_id:
            # Test operations on the created trigger
            test_get_trigger(trigger_id)
            test_manual_trigger(trigger_id)
            test_disable_trigger(trigger_id)
            test_enable_trigger(trigger_id)
            
            # Cleanup
            print("\n" + "-" * 40)
            print("Cleaning up...")
            print("-" * 40)
            test_delete_trigger(trigger_id)
        
        # Test natural language creation
        print("\n" + "-" * 40)
        print("Testing Natural Language creation...")
        print("-" * 40)
        nl_trigger_id = test_create_from_nl()
        if nl_trigger_id:
            test_delete_trigger(nl_trigger_id)
        
        print("\n" + "=" * 60)
        print("All tests completed!")
        print("=" * 60)
        
    except requests.exceptions.ConnectionError:
        print(f"\nERROR: Cannot connect to {BASE_URL}")
        print("Make sure the server is running: python -m uvicorn app.main:app --host 0.0.0.0 --port 8000")
    except Exception as e:
        print(f"\nERROR: {e}")
        import traceback
        traceback.print_exc()
