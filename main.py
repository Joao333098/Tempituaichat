import requests

# Visit https://huggingface.co/bert-base-uncased to learn more about the model used in this template.

API_URL = "https://api-inference.huggingface.co/models/bert-base-uncased"

masked_phrase = "I want a pet [MASK] that I can take for a walk."

def query(payload):
	response = requests.post(API_URL, json=payload)
	return response.json()
	
output = query({
	"inputs": masked_phrase,
})

print(f"Input: ", masked_phrase)
print(f"Output: ", output[0]['sequence'])
