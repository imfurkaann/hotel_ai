# Hotel AI

Misafir asistanı. Ölçüt sırası: **doğruluk, hız, maliyet**.

## Kullanılacak skill'ler

Bu projede kod yazarken, düzeltirken veya incelerken işe başlamadan önce ilgili skill çağrılır:

- `ponytail:ponytail` — görevi tam çözen en küçük değişiklik; fazla mühendislik yok.
- `andrej-karpathy-skills:karpathy-guidelines` — varsayımları açık söyle, cerrahi değişiklik yap, başarı ölçütünü doğrula.
- `superpowers:*` — özellik ve hata düzeltmede `test-driven-development`, hatada `systematic-debugging`, "bitti" demeden önce `verification-before-completion`.
- `caveman` (kuruluysa) — kısa, dolgusuz anlatım. Teknik doğruluk ve kullanıcıya Türkçe, anlaşılır cevap önce gelir.

- `fastapi-patterns`, `python-architecture-review` (kuruluysa) — API katmanı ve mimari inceleme işlerinde.
- `claude-api` — yalnız Claude/Anthropic modeli kullanılan kodda. Asistan şu an OpenAI kullanıyor.

Skill'ler çelişirse: kullanıcının isteği, sonra doğrulama ve test, sonra kısalık.

## Oturum hijyeni

- Büyük özellikte önce plan, onaydan sonra kod.
- Uzun komut çıktısını kes veya dosyaya yazıp ilgili kısmını oku.
- Bu dosya kısa kalsın: her oturumda baştan yüklenir.
- Basit işte küçük model (`/model`), iş bitince `/clear`: bunları kullanıcı yapar, gerektiğinde hatırlat.

## Kod

- Asistanın çekirdeği `backend/core/`: otel bilgisi istemin içinde, tur başına tek model çağrısı.
- Testler: `venv/Scripts/python.exe -m pytest tests/`
- Değerlendirme (API ücreti oluşturur): `python run_evals.py live --grade`. Yalnız son başarısızlar: `--failed-from evals/results/<koşu>.graded.json` (önceki koşuyla farkı da yazar).
