# Компоновка эталона в 3D

Это компоновочный «скелет» ВАЗ-2101: габаритный объём, колёса на своих базе и колее и точки посадки пассажиров. Кузова здесь нет намеренно — часть II книги начинается именно с такой схемы, а форма появляется только в части III.

<model-viewer src="../../assets/models/vaz2101_package.glb"
  alt="Компоновочная схема ВАЗ-2101: габаритный объём, колёса и точки посадки"
  camera-controls touch-action="pan-y" auto-rotate
  camera-orbit="35deg 70deg 65%" shadow-intensity="0.6"
  style="width:100%;height:420px;background:var(--md-code-bg-color);border-radius:8px">
</model-viewer>

Вращайте модель мышью или пальцем, колёсиком приближайте.

| Цвет | Что это |
| --- | --- |
| Синий полупрозрачный | габаритный объём: длина × ширина × высота от просвета до крыши |
| Чёрный | колёса 155SR13 |
| Оранжевый | оси: передняя и задняя |
| Красный | H-точки водителя и пассажиров (оценка) |

## Откуда модель

Модель строит скрипт `models/scripts/build_package.py` из файла `models/reference/vaz2101.yaml`. Поменяйте в файле базу, колею или свесы и запустите скрипт заново — модель на сайте обновится. Тем же скриптом строится компоновка нашей машины (глава 2.2):

<model-viewer src="../../assets/models/our_package.glb"
  alt="Компоновка нашей машины: габарит, колёса, точки посадки, зоны под полом и баллоны метана"
  camera-controls touch-action="pan-y" auto-rotate
  camera-orbit="35deg 75deg 70%" shadow-intensity="0.6"
  style="width:100%;height:420px;background:var(--md-code-bg-color);border-radius:8px">
</model-viewer>

Оранжевые бруски — зоны Z1 и Z2 под полом, зелёные — баллоны метана.

Поверх компоновки — объём кузова (глава 3.2): сечения, протянутые по силуэту главы 3.1. Модель строит `models/scripts/surfaces.py`.

<model-viewer src="../../assets/models/our_body.glb"
  alt="Объёмная модель кузова нашей машины: лофт сечений, стёкла, колёса"
  camera-controls touch-action="pan-y" auto-rotate
  camera-orbit="35deg 75deg 70%" shadow-intensity="0.6"
  style="width:100%;height:420px;background:var(--md-code-bg-color);border-radius:8px">
</model-viewer>
