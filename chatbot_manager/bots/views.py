from rest_framework import viewsets
from .models import Bot, BotFile
from .forms import BotForm, BotFileForm
from django.shortcuts import render, redirect, get_object_or_404
from .serializers import BotSerializer

class BotViewSet(viewsets.ModelViewSet):
    queryset = Bot.objects.all()
    serializer_class = BotSerializer


# View to list all bots
def bot_list(request):
    bots = Bot.objects.all()
    return render(request, 'bots/bot_list.html', {'bots': bots})

# View to create a new bot
def bot_create(request):
    if request.method == 'POST':
        form = BotForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('bot-list')  # Redirect to the list of bots
    else:
        form = BotForm()
    return render(request, 'bots/bot_create.html', {'form': form})


# Edit bot with file handling
def bot_edit(request, pk):
    bot = get_object_or_404(Bot, pk=pk)
    if request.method == 'POST':
        # Process the bot form
        form = BotForm(request.POST, instance=bot)
        file_form = BotFileForm(request.POST, request.FILES)

        if form.is_valid():
            form.save()

        if file_form.is_valid():
            # Handle file uploads
            uploaded_files = request.FILES.getlist('files')
            for file in uploaded_files:
                BotFile.objects.create(bot=bot, file=file)

        return redirect('bot-edit', pk=pk)

    else:
        form = BotForm(instance=bot)
        file_form = BotFileForm()

    # Get existing files for display
    files = bot.files.all()
    return render(request, 'bots/bot_edit.html', {'form': form, 'file_form': file_form, 'files': files, 'bot': bot})


def delete_file(request, pk):
    file = get_object_or_404(BotFile, pk=pk)
    bot_id = file.bot.id
    file.delete()
    return redirect('bot-edit', pk=bot_id)
