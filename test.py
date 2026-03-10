import os
import sys
from openai import OpenAI
import argparse

def test_key(api_key: str) -> bool:
    client = OpenAI(api_key=api_key)
    try:
        models = client.models.list()
        print(f"✅ Key valid: Access to {len(list(models.data))} models confirmed.")
        return True
    except Exception as e:
        print(f"❌ Key invalid: {str(e)}")
        return False

def ask_question(api_key: str, question: str):
    client = OpenAI(api_key=api_key)
    try:
        completion = client.chat.completions.create(
            model="gpt-4o",  # change if your account uses a different model name
            messages=[
                {"role": "system", "content": "You are a helpful assistant."},
                {"role": "user", "content": question},
            ],
            max_tokens=64,
        )
        answer = completion.choices[0].message.content
        print("✅ Model answer:")
        print(answer)
    except Exception as e:
        print(f"❌ Error while asking question: {str(e)}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Test OpenAI API key and optionally ask a question."
    )
    parser.add_argument("--key", "-k", help="API key (or use --env)")
    parser.add_argument(
        "--env",
        action="store_true",
        help="Use OPENAI_API_KEY from environment instead of --key",
    )
    parser.add_argument(
        "--question",
        "-q",
        help="Question to ask if key is valid (optional)",
    )
    args = parser.parse_args()

    if args.env:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            print("❌ No OPENAI_API_KEY env var set.")
            sys.exit(1)
    elif args.key:
        api_key = args.key
    else:
        print("Usage: python test.py --key sk-... [--question '...'] or --env [--question '...']")
        sys.exit(1)

    if test_key(api_key) and args.question:
        ask_question(api_key, args.question)
