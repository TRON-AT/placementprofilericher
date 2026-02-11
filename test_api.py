import requests
import pandas as pd
import io
import tempfile
import os

# Create a simple test Excel file
data = {
    'RollNo': ['001', '002'],
    'LeetCodeURL': ['https://leetcode.com/u/testuser1', 'https://leetcode.com/u/testuser2'],
    'CodeforcesURL': ['https://codeforces.com/profile/testuser1', 'https://codeforces.com/profile/testuser2'],
    'LinkedInURL': ['https://linkedin.com/in/testuser1', 'https://linkedin.com/in/testuser2'],
    'GitHubURL': ['https://github.com/testuser1', 'https://github.com/testuser2']
}

df = pd.DataFrame(data)

# Save to bytes buffer
buffer = io.BytesIO()
with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
    df.to_excel(writer, index=False)
    
buffer.seek(0)

# Test the API
try:
    files = {'excel': ('test.xlsx', buffer.getvalue(), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
    response = requests.post('http://127.0.0.1:5000/enrich', files=files, timeout=30)
    
    print(f"Status Code: {response.status_code}")
    print(f"Headers: {dict(response.headers)}")
    
    if response.status_code == 200:
        # Save the response to a file
        with open('test_output.zip', 'wb') as f:
            f.write(response.content)
        print("Response saved as test_output.zip")
    else:
        print(f"Error Response: {response.text}")
        
except requests.exceptions.RequestException as e:
    print(f"Request failed: {e}")
except Exception as e:
    print(f"Test failed: {e}")
