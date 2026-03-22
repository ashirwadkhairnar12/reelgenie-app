cd /home/ubuntu/reelgenie
python3 -c "
from google import genai
import os
from dotenv import load_dotenv
load_dotenv()

client = genai.Client(api_key=os.getenv('GEMINI_API_KEY'))

# List available models
for m in client.models.list():
    print(m.name)
"
