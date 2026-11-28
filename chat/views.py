from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from chat.models import Thread
from main.models import Profile

User = get_user_model()


@login_required
def messages_page(request):
    threads = Thread.objects.by_user(user=request.user).prefetch_related('chatmessage_thread')
    user_profile = Profile.objects.get(user=request.user)

    thread = threads[0] if threads else None
    second_person_profile = None
    if thread:
        if request.user == thread.first_person:
            other_person = thread.second_person
        else:
            other_person = thread.first_person
        second_person_profile = Profile.objects.get(user=other_person)

    context = {
        'Threads': threads,
        'user_profile': user_profile,
        'second_person_profile': second_person_profile,
    }
    return render(request, 'messages.html', context)


@login_required
@require_POST
def create_thread_api(request):
    try:
        other_id = int(request.POST.get('second_person_id', ''))
    except ValueError:
        return redirect('messages')

    if other_id == request.user.id or not User.objects.filter(pk=other_id).exists():
        return redirect('messages')

    already_exists = Thread.objects.filter(
        Q(first_person=request.user, second_person_id=other_id)
        | Q(first_person_id=other_id, second_person=request.user)
    ).exists()
    if not already_exists:
        Thread.objects.create(first_person=request.user, second_person_id=other_id)

    return redirect('messages')
