from .models import ConfiguracionLocal

def info_local(request):
    config, created = ConfiguracionLocal.objects.get_or_create(id=1)
    return {'config_local': config}