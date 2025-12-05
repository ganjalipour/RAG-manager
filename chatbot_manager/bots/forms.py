from django import forms
from .models import Bot

class BotForm(forms.ModelForm):
    class Meta:
        model = Bot
        fields = ['name', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter bot name'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'placeholder': 'Enter bot description'}),
        }

# Custom widget for handling multiple files
class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True  # Enable multiple file selection


# Custom field for handling multiple files
class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput())
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single_file_clean = super().clean
        if isinstance(data, (list, tuple)):  # Handle multiple files
            result = [single_file_clean(d, initial) for d in data]
        else:  # Handle single file
            result = single_file_clean(data, initial)
        return result


# Form for handling file uploads
class BotFileForm(forms.Form):
    files = MultipleFileField(label='Select files', required=False)

