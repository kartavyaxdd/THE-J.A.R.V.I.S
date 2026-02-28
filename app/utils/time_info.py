import datetime

def get_time_information() -> str:
    """Return a few lines of text with the current date and time. This is
    injected into the system prompt so the LLM can answer 'what day is it?'
    and similar questions. Called by both GrogService and RealtimeGrogService.
    """
    now = datetime.datetime.now()
    return (
        f"Current Real-time Information:\n"
        f"Day: {now.strftime('%A')}\n"
        f"Date: {now.strftime('%d')}\n"
        f"Month: {now.strftime('%B')}\n"
        f"Year: {now.strftime('%Y')}\n"
        f"Time: {now.strftime('%H')} hours, {now.strftime('%M')} minutes, {now.strftime('%S')} seconds\n"
    )