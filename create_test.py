import pandas as pd

# Create a simple test Excel file
data = {
    'RollNo': ['001'],
    'LeetCodeURL': ['https://leetcode.com/u/testuser'],
    'CodeforcesURL': ['https://codeforces.com/profile/testuser'],
    'LinkedInURL': ['https://linkedin.com/in/testuser'],
    'GitHubURL': ['https://github.com/testuser']
}

df = pd.DataFrame(data)
df.to_excel('test.xlsx', index=False)
print("Test Excel file created: test.xlsx")
