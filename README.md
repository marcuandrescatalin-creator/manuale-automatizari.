# Manuale automatizări

Catalog mobil pentru plăci de comandă, porți și bariere. GitHub Pages este public. Redistribuiți numai materiale pentru care aveți drepturi.

## Publicare automată

GitHub Actions afișează mai întâi toate modelele din catalog, reutilizând fișierele locale din ultima arhivă disponibilă. Apoi încearcă să importe PDF-urile și fotografiile din sursele configurate și publică o versiune completată. Fișierele vechi rămân disponibile dacă o sursă e temporar inaccesibilă. Rularea se declanșează la modificări relevante pe main, manual sau în fiecare luni. Nu descoperă singură toate sursele noi de pe internet. În Actions, raportul de import indică fișierele care necesită verificare. Modelele fără materiale rămân vizibile și sunt marcate explicit. Dacă arhiva precedentă expiră, este necesar un build inițial nou.
