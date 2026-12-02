from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import F, OuterRef, Q, Subquery
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from chat.models import ChatMessage, Thread

User = get_user_model()

MESSAGE_LIMIT = 100


@login_required
def messages_page(request):
    latest = ChatMessage.objects.filter(thread=OuterRef('pk')).order_by('-timestamp', '-id')
    threads = (
        Thread.objects.by_user(user=request.user)
        .annotate(
            last_activity=Subquery(latest.values('timestamp')[:1]),
            last_text=Subquery(latest.values('message')[:1]),
            last_sender_id=Subquery(latest.values('user_id')[:1]),
        )
        .order_by(F('last_activity').desc(nulls_last=True), '-timestamp')
    )

    conversations = []
    for thread in threads:
        if thread.first_person_id == request.user.id:
            other = thread.second_person
        else:
            other = thread.first_person
        if other is None:
            continue
        conversations.append({
            'thread': thread,
            'other': other,
            'profile': getattr(other, 'profile', None),
            'url': f"{reverse('messages')}?thread={thread.id}",
            'last_activity': thread.last_activity,
            'last_text': thread.last_text,
            'sent_by_me': thread.last_sender_id == request.user.id,
        })

    requested = request.GET.get('thread', '')
    active = next((c for c in conversations if str(c['thread'].id) == requested), None)
    thread_requested = active is not None
    if active is None and conversations:
        active = conversations[0]

    chat_messages = []
    if active:
        newest = ChatMessage.objects.filter(thread=active['thread']).order_by('-timestamp', '-id')[:MESSAGE_LIMIT]
        chat_messages = list(reversed(list(newest)))

    # "chat_messages", not "messages": that name belongs to the flash message framework.
    return render(request, 'messages.html', {
        'conversations': conversations,
        'active': active,
        'thread_requested': thread_requested,
        'chat_messages': chat_messages,
    })


@login_required
@require_POST
def create_thread_api(request):
    try:
        other_id = int(request.POST.get('second_person_id', ''))
    except ValueError:
        return redirect('messages')

    if other_id == request.user.id or not User.objects.filter(pk=other_id).exists():
        return redirect('messages')

    thread = Thread.objects.filter(
        Q(first_person=request.user, second_person_id=other_id)
        | Q(first_person_id=other_id, second_person=request.user)
    ).first()
    if thread is None:
        thread = Thread.objects.create(first_person=request.user, second_person_id=other_id)

    return redirect(f"{reverse('messages')}?thread={thread.id}")
