import uuid

from django.db import transaction
from django.db.models import F
from django.http import Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST
from django.contrib.auth.models import User, auth
from django.contrib import messages 
from .models import Profile, Post, LikePost, FollowersCount
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse 
from itertools import chain
from django.http import JsonResponse
import random
import requests
from django.conf import settings as django_settings
# from django.urls import reverse

# from chat.models import Thread

# Create your views here.

@login_required(login_url='login_or_register')
def index(request):
    user_object = User.objects.get(username=request.user.username)
    user_profile = Profile.objects.get(user=user_object)

    user_following_list = []
    feed = []

    user_following = FollowersCount.objects.filter(follower=request.user.username)

    for users in user_following:
        user_following_list.append(users.user)

    for usernames in user_following_list:
        feeds_lists = Post.objects.filter(user=usernames)
        feed.append(feeds_lists)

    feed_list = list(chain(*feed))

    # Fetch profile images for each post
    for post in feed_list:
        post.profile_image = Profile.objects.get(user__username=post.user).profileimg

    #user suggestion starts
    all_users = User.objects.all()
    user_following_all = []

    for user in user_following:
        user_list = User.objects.get(username=user.user)
        user_following_all.append(user_list)

    new_suggestions_list = [x for x in list(all_users) if (x not in list(user_following_all))]
    current_user = User.objects.filter(username=request.user.username)
    final_suggestions_list = [x for x in list(new_suggestions_list) if (x not in list(current_user))]
    random.shuffle(final_suggestions_list)

    username_profile = []
    username_profile_list = []
    
    for users in final_suggestions_list:
        username_profile.append(users.id)

    for ids in username_profile:
        profile_list = Profile.objects.filter(id_user=ids)
        username_profile_list.append(profile_list)

    suggestions_username_profile_list = list(chain(*username_profile_list))


    posts = Post.objects.all()
    return render(request, 'index.html', {'user_profile': user_profile, 'posts': feed_list, 'suggestions_username_profile_list':suggestions_username_profile_list[:4]})

@login_required(login_url='login_or_register')
def upload(request):
    if request.method == 'POST':
        user = request.user.username
        image = request.FILES.get('image_upload')  # Make sure this matches your form's input name
        caption = request.POST.get('caption', '')  # Safer get() with default

        # Validate image exists
        if not image:
            messages.error(request, "You must select an image to upload!")
            return redirect('/')  # Or return to upload page if you have one

        # Create and save post
        try:
            new_post = Post.objects.create(user=user, image=image, caption=caption)
            messages.success(request, "Post uploaded successfully!")
            return redirect('/')
        except Exception as e:
            messages.error(request, f"Error uploading post: {str(e)}")
            return redirect('/')

    return redirect('/')

@login_required(login_url='login_or_register')
def search(request):
    user_object = User.objects.get(username=request.user.username)
    user_profile = Profile.objects.get(user=user_object)

    username_profile_list = []

    if request.method == 'POST':
        username = request.POST['username']
        username_object = User.objects.filter(username__icontains=username)

        username_profile = []
        username_profile_list =[]

        for users in username_object:
            username_profile.append(users.id)

        for ids in username_profile:
            profile_lists = Profile.objects.filter(id_user=ids)
            username_profile_list.append(profile_lists)

        username_profile_list = list(chain(*username_profile_list))
    return render(request, 'search.html', {'user_profile': user_profile, 'username_profile_list':username_profile_list})

@login_required(login_url='login_or_register')
@require_POST
def like_post(request):
    try:
        post_id = uuid.UUID(request.POST.get('post_id', ''))
    except ValueError:
        raise Http404('Invalid post id')

    post = get_object_or_404(Post, id=post_id)
    username = request.user.username

    with transaction.atomic():
        existing_like = LikePost.objects.filter(post_id=str(post.id), username=username)
        if existing_like.exists():
            existing_like.delete()
            Post.objects.filter(pk=post.pk).update(num_of_likes=F('num_of_likes') - 1)
        else:
            LikePost.objects.create(post_id=str(post.id), username=username)
            Post.objects.filter(pk=post.pk).update(num_of_likes=F('num_of_likes') + 1)

    return redirect('/')


@login_required(login_url='login_or_register')
def profile(request, pk):
    user_object = User.objects.get(username=pk)
    user_profile = Profile.objects.get(user=user_object)
    user_posts = Post.objects.filter(user=pk)
    user_post_length = len(user_posts)
    
    # Filter posts that have images (exclude empty or null image fields)
    user_posts = Post.objects.filter(user=pk).exclude(image__isnull=True).exclude(image='')

    # Get the ID of the profile user
    other_user_id = user_profile.user.id

    follower = request.user.username
    user = pk

    if FollowersCount.objects.filter(follower=follower, user=user).first():
        button_text = 'Unfollow'
    else:
        button_text = 'Follow'


    user_followers = len(FollowersCount.objects.filter(user=pk))
    user_following = len(FollowersCount.objects.filter(follower=pk))

    context = {
        'user_object': user_object,
        'user_profile': user_profile,
        'user_posts': user_posts,
        'user_post_length': user_post_length,
        'button_text' : button_text,
        'user_followers': user_followers,
        'user_following': user_following,
        'other_user_id': other_user_id,  # Pass other_user_id to the context

    }
    return render(request, 'profile.html', context)

@login_required(login_url='login_or_register')
def follow(request):
    if request.method != 'POST':
        return redirect('/')

    follower = request.user.username
    user = request.POST.get('user', '')

    if not user or user == follower or not User.objects.filter(username=user).exists():
        return redirect('/')

    existing = FollowersCount.objects.filter(follower=follower, user=user)
    if existing.exists():
        existing.delete()
    else:
        FollowersCount.objects.create(follower=follower, user=user)
    return redirect('profile', pk=user)


@login_required(login_url='login_or_register')
def settings(request):
    user_profile = Profile.objects.get(user=request.user)

    if request.method == 'POST':

        if request.FILES.get('image') == None:
            image = user_profile.profileimg
            bio = request.POST['bio']
            location = request.POST['location']

            user_profile.profileimg  = image
            user_profile.bio = bio
            user_profile.location = location
            user_profile.save()
        if request.FILES.get('image') != None:
            image = request.FILES.get('image')
            bio = request.POST['bio']
            location = request.POST['location']

            user_profile.profileimg  = image
            user_profile.bio = bio
            user_profile.location = location
            user_profile.save()
        return redirect('settings')

    return render(request, 'setting.html',{'user_profile': user_profile, 'is_settings_page': True   })

   

@login_required(login_url='login_or_register')
def logout(request):
    auth.logout(request)
    return redirect('login_or_register')




def proxy_news(request):
    api_key = django_settings.NEWS_API_KEY
    if not api_key:
        return JsonResponse({'error': 'News API key is not configured'}, status=503)
    try:
        response = requests.get(
            'https://newsapi.org/v2/top-headlines',
            params={'sources': 'bbc-news', 'apiKey': api_key},
            timeout=5,
        )
        response.raise_for_status()
        return JsonResponse(response.json())
    except requests.RequestException:
        return JsonResponse({'error': 'News service unavailable'}, status=502)




@login_required(login_url='signin')
def Library(request):
    return render(request, 'Library.html')

@login_required(login_url='signin')
def Book(request):
    return render(request, 'book.html')




def login_or_register(request):
    if request.method == 'POST':
        if 'signup' in request.POST:
            # Signup Logic
            username = request.POST['username']
            email = request.POST['email']
            password = request.POST['password']
            password2 = request.POST['password2']
            
            if password == password2:
                if User.objects.filter(email=email).exists():
                    messages.info(request, 'Email Taken')
                    return redirect('login_or_register')
                elif User.objects.filter(username=username).exists():
                    messages.info(request, 'Username taken')
                    return redirect('login_or_register')
                else:
                    user = User.objects.create_user(username=username, email=email, password=password)
                    user.save()

                    # Log user in and direct to settings page
                    user_login = auth.authenticate(username=username, password=password)
                    auth.login(request, user_login)

                    # Create profile object for the new user
                    user_model = User.objects.get(username=username)
                    new_profile = Profile.objects.create(user=user_model, id_user=user_model.id)
                    new_profile.save()

                    return redirect('settings')
            else:
                messages.info(request, 'Passwords do not match!')
                return redirect('login_or_register')
        elif 'signin' in request.POST:
            # Signin Logic
            username = request.POST['username']
            password = request.POST['password']

            user = auth.authenticate(username=username, password=password)

            if user is not None:
                auth.login(request, user)
                return redirect('/')
            else:
                messages.info(request, 'Invalid credentials')
                return redirect('login_or_register')
    return render(request, 'LoginorRegister.html')


