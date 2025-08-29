from django.core.exceptions import ValidationError
from django.utils import timezone
from django.db import models

# =====================
# Type de poulet
# =====================
class TypePoulet(models.Model):
    nom = models.CharField(max_length=50, unique=True)  # ex : chair, pondeuse
    description = models.TextField(blank=True, null=True)

    def __str__(self):
        return self.nom

# =====================
# Bascourier (responsable poulailler)
# =====================
class Bascourier(models.Model):
    nom = models.CharField(max_length=50)
    prenom = models.CharField(max_length=50)
    contact = models.CharField(max_length=50, blank=True)

    def __str__(self):
        return f"{self.nom} {self.prenom}"

# =====================
# Ferme
# =====================
class Ferme(models.Model):
    nom = models.CharField(max_length=100)
    adresse = models.TextField(blank=True, null=True)

    def __str__(self):
        return self.nom

# =====================
# Poulailler
# =====================
class Poulailler(models.Model):
    STATUT_CHOICES = [
        ('libre', 'Libre'),
        ('occupe', 'Occupé')
    ]

    code = models.CharField(max_length=20, unique=True)
    capacite_max = models.PositiveIntegerField()
    statut = models.CharField(max_length=10, choices=STATUT_CHOICES, default='libre')
    ferme = models.ForeignKey(Ferme, on_delete=models.CASCADE, related_name='poulaillers')
    bascourier = models.ForeignKey(Bascourier, on_delete=models.SET_NULL, null=True, blank=True, related_name='poulaillers')

    def __str__(self):
        return f"{self.code} ({self.statut})"


# =====================
# Bande de poulets
# =====================
class Bande(models.Model):
    STATUT_CHOICES = [
        ('en_cours', 'En cours'),
        ('cloturee', 'Clôturée')
    ]

    date_entree = models.DateField(default=timezone.now)
    nombre_initial = models.PositiveIntegerField()
    prix_acquisition = models.DecimalField(max_digits=10, decimal_places=2)  # prix par poussin
    type_poulet = models.ForeignKey(TypePoulet, on_delete=models.CASCADE, related_name='bandes')
    poulailler = models.ForeignKey(Poulailler, on_delete=models.CASCADE, related_name='bandes')
    statut = models.CharField(max_length=10, choices=STATUT_CHOICES, default='en_cours')

    def __str__(self):
        return f"Bande {self.id} - {self.type_poulet.nom} ({self.statut})"

    # =====================
    # Validation : nombre_initial <= capacite du poulailler
    # =====================
    def clean(self):
        if self.nombre_initial > self.poulailler.capacite_max:
            raise ValidationError(
                f"Le nombre initial ({self.nombre_initial}) dépasse la capacité du poulailler ({self.poulailler.capacite_max})")

    def save(self, *args, **kwargs):
        self.clean()  # applique la validation avant sauvegarde
        super().save(*args, **kwargs)

    def cloturer(self):
        # 1. Vérifier que la bande n'est pas déjà clôturée
        if self.statut == 'cloturee':
            raise ValidationError("Cette bande est déjà clôturée.")

        # 2. Mettre à jour le statut
        self.statut = 'cloturee'
        self.save()

        # 3. Libérer le poulailler
        self.poulailler.statut = 'libre'
        self.poulailler.save()

        # 4. Calculer le bilan
        bilan = {}

        # Nombre de poulets restants
        total_decedes = sum(suivi.decedes for suivi in self.suivis.all())
        total_vendus = sum(vente.nombre_poulets_vendus for vente in self.ventes.all())
        restants = max(self.nombre_initial - total_decedes - total_vendus, 0)

        bilan['nombre_initial'] = self.nombre_initial
        bilan['decedes'] = total_decedes
        bilan['restants'] = restants

        # Quantité totale de produits consommés
        consommations = ConsommationProduit.objects.filter(suivi__bande=self)
        total_produits = {}
        for c in consommations:
            if c.produit.nom in total_produits:
                total_produits[c.produit.nom] += c.quantite
            else:
                total_produits[c.produit.nom] = c.quantite
        bilan['consommation_produits'] = total_produits

        # Coût total = prix d'acquisition + coût des produits
        cout_acquisition = self.nombre_initial * self.prix_acquisition
        cout_produits = sum(c.quantite * 0 for c in consommations)  # tu peux ajouter prix unitaire des produits si besoin
        bilan['cout_total'] = cout_acquisition + cout_produits

        # Revenus des ventes
        revenus = sum(v.nombre_poulets_vendus * v.prix_unitaire for v in self.ventes.all())
        bilan['revenus'] = revenus

        # Résultat
        bilan['resultat'] = revenus - bilan['cout_total']

        return bilan


# ======================
# Produits
#=======================

class Produit(models.Model):
    CATEGORIE_CHOICES = [
        ('aliment', 'Aliment'),
        ('medicament', 'Médicament'),
        ('vitamine', 'Vitamine'),
        ('autre', 'Autre')
    ]

    nom = models.CharField(max_length=50)
    categorie = models.CharField(max_length=10, choices=CATEGORIE_CHOICES)
    unite_mesure = models.CharField(max_length=20)  # ex: kg, litre
    stock_disponible = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    def __str__(self):
        return self.nom
# ======================
# SuiviBande
#=======================

class SuiviBande(models.Model):
    bande = models.ForeignKey(Bande, on_delete=models.CASCADE, related_name='suivis')
    date = models.DateField(default=timezone.now)
    decedes = models.PositiveIntegerField(default=0)
    poids_moyen = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)  # grammes ou kg

    # Calcul automatique des poulets restants
    poulets_restants = models.PositiveIntegerField(default=0, editable=False)

    def save(self, *args, **kwargs):
        # Calcul du cumul des décès
        cumul_decedes = sum(suivi.decedes for suivi in self.bande.suivis.all())
        self.poulets_restants = max(self.bande.nombre_initial - cumul_decedes, 0)
        super().save(*args, **kwargs)

# ======================
# ConsommationProduit
#=======================
class ConsommationProduit(models.Model):
    suivi = models.ForeignKey(SuiviBande, on_delete=models.CASCADE, related_name='consommations')
    produit = models.ForeignKey(Produit, on_delete=models.CASCADE)
    quantite = models.DecimalField(max_digits=10, decimal_places=2)

    def save(self, *args, **kwargs):
        # Décrémenter le stock du produit automatiquement
        if self.produit.stock_disponible < self.quantite:
            raise ValidationError(f"Stock insuffisant pour {self.produit.nom}")
        self.produit.stock_disponible -= self.quantite
        self.produit.save()
        super().save(*args, **kwargs)

# ======================
# Client
#=======================

class Client(models.Model):
    nom = models.CharField(max_length=100)
    contact = models.CharField(max_length=50, blank=True, null=True)
    adresse = models.TextField(blank=True, null=True)

    def __str__(self):
        return self.nom

# ======================
# Vente
#=======================

class Vente(models.Model):
    bande = models.ForeignKey(Bande, on_delete=models.CASCADE, related_name='ventes')
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name='ventes')
    date_vente = models.DateField(default=timezone.now)
    nombre_poulets_vendus = models.PositiveIntegerField()
    prix_unitaire = models.DecimalField(max_digits=10, decimal_places=2)

    def save(self, *args, **kwargs):
        # Vérifie qu'on ne vend pas plus de poulets que ce qui reste
        total_vendus = sum(v.nombre_poulets_vendus for v in self.bande.ventes.all())
        poulets_restants = self.bande.nombre_initial - total_vendus
        if self.nombre_poulets_vendus > poulets_restants:
            raise ValidationError(
                f"Impossible de vendre {self.nombre_poulets_vendus} poulets, seulement {poulets_restants} restants.")

        super().save(*args, **kwargs)

