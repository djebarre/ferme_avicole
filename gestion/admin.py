from django.contrib import admin
from .models import Ferme, Poulailler, Bascourier, TypePoulet, Bande, Produit, SuiviBande, ConsommationProduit, Client, \
    Vente

admin.site.register(Ferme)
admin.site.register(Poulailler)
admin.site.register(Bascourier)
admin.site.register(TypePoulet)
admin.site.register(Bande)
admin.site.register(Produit)
admin.site.register(SuiviBande)
admin.site.register(ConsommationProduit)
admin.site.register(Client)
admin.site.register(Vente)