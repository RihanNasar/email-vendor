"""Test the jobs API endpoint directly"""
import requests
import json

base_url = "http://localhost:8000/api/v1"

print("\n" + "="*80)
print("Testing Jobs API Endpoints")
print("="*80)

# Test 1: Get all jobs
print("\n1. GET /jobs/ (all jobs):")
try:
    response = requests.get(f"{base_url}/jobs/", params={"limit": 100})
    print(f"   Status: {response.status_code}")
    if response.status_code == 200:
        jobs = response.json()
        print(f"   Found {len(jobs)} jobs")
        for job in jobs[:5]:
            print(f"   - Job #{job['id']}: {job['subject']} (transport={job.get('transport_mode')}, customs={job.get('customs_status')})")
    else:
        print(f"   Error: {response.text}")
except Exception as e:
    print(f"   Error: {e}")

# Test 2: Get freight jobs
print("\n2. GET /jobs/?job_type=freight:")
try:
    response = requests.get(f"{base_url}/jobs/", params={"job_type": "freight", "limit": 100})
    print(f"   Status: {response.status_code}")
    if response.status_code == 200:
        jobs = response.json()
        print(f"   Found {len(jobs)} freight jobs")
        for job in jobs[:5]:
            print(f"   - Job #{job['id']}: {job['subject']} (transport={job.get('transport_mode')})")
    else:
        print(f"   Error: {response.text}")
except Exception as e:
    print(f"   Error: {e}")

# Test 3: Get clearance jobs
print("\n3. GET /jobs/?job_type=clearance:")
try:
    response = requests.get(f"{base_url}/jobs/", params={"job_type": "clearance", "limit": 100})
    print(f"   Status: {response.status_code}")
    if response.status_code == 200:
        jobs = response.json()
        print(f"   Found {len(jobs)} clearance jobs")
        print(f"\n   Showing ALL clearance jobs:")
        for job in jobs:
            subject = job.get('subject', 'N/A')
            customs = job.get('customs_status', 'None')
            docs = job.get('required_documents', 'None')
            transport = job.get('transport_mode', 'None')
            email = job.get('email_id', 'N/A')
            print(f"   - Job #{job.get('id', '?')}: Subject='{subject}' | customs={customs} | docs={docs} | transport={transport} | email_id={email}")
    else:
        print(f"   Error: {response.text}")
except Exception as e:
    print(f"   Error: {e}")

print("\n" + "="*80)
