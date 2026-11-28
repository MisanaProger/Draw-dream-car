# Рисуем автомобиль мечты

Интерактивная книга о разработке автомобиля: от эскиза до цифрового двойника, готового к производству. Продолжение книги «Жигули глазами инженера».

Сайт книги: https://misanaproger.github.io/Draw-dream-car/

Сайт книги собирается из папки `docs/` и публикуется на GitHub Pages. В папке `models/` лежат исходные данные и скрипты, из которых строятся все модели на сайте.

## Быстрый старт

```bash
pip install -r requirements.txt
python models/scripts/build_package.py   # 3D-модель компоновки эталона
mkdocs serve                             # http://127.0.0.1:8000
```

## Публикация

При каждом push в ветку `main` workflow `.github/workflows/pages.yml` собирает сайт и выкладывает его на GitHub Pages. В настройках репозитория нужно один раз выбрать: Settings → Pages → Source: GitHub Actions.

## Сторонние библиотеки

- [model-viewer](https://github.com/google/model-viewer) — просмотр 3D-моделей, Apache-2.0 (`docs/assets/vendor/model-viewer/LICENSE`)
- [KaTeX](https://github.com/KaTeX/KaTeX) — формулы, MIT (`docs/assets/vendor/katex/LICENSE`)
- [MkDocs Material](https://squidfunk.github.io/mkdocs-material/) — тема сайта

## Лицензия

Лицензия текста и моделей будет выбрана автором.
