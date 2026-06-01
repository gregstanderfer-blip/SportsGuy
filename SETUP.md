# Setup Instructions

## Before Running

### 1. Create a `config.py` file
Copy `config.example.py` to `config.py` and add your actual values:
```bash
cp config.example.py config.py
```

Then edit `config.py` and replace the placeholders:
```python
OPENAI_API_KEY = "your_actual_openai_api_key"

PHONE_NUMBERS = {
    "nick": "6024008717",
    "greg": "6024719716",
    "caitlyn": "5625050269",
    "kelsey": "8583530325",
    "nick_2": "3237398496",
}
```

### 2. Update Phone Numbers (optional)
Modify the phone numbers in `config.py` to match your contacts.

### 3. Activate Virtual Environment
Before running the scripts, activate your virtual environment:
```bash
source venv/bin/activate
```

## Running the Scripts

```bash
# Run the script
python sportsguysimage.py
```

## Security Notes

- **Never** commit your `config.py` file to version control
- The `.gitignore` file is configured to prevent this
- Always use the `config.py` file for sensitive data like API keys and phone numbers
- `config.example.py` is safe to commit - it only contains placeholders
