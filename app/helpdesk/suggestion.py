from .ports import SuggestionCapability
from .schemas import ReplySuggestion, TicketInput


def suggest(ticket: TicketInput, capability: SuggestionCapability) -> ReplySuggestion:
    text = capability.suggest(ticket.text)
    return ReplySuggestion(ticket_id=ticket.ticket_id, suggestion=text)
