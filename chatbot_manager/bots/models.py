from django.db import models

class Bot(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

class BotFile(models.Model):
    bot = models.ForeignKey(Bot, related_name='files', on_delete=models.CASCADE)
    file = models.FileField(upload_to='bot_files/')
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.bot.name} - {self.file.name}"