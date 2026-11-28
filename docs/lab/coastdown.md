# Калькулятор: тест выбега

Машина на нейтрали тормозится только качением и воздухом. По времени выбега на двух интервалах скорости можно найти и коэффициент сопротивления качению $f$, и $C_xA$ — без аэродинамической трубы. Метод подробно разобран в главе 13 первой книги; в части VI этой книги им же будем проверять цифровой двойник.

$$
m_э \frac{dv}{dt} = -\left(m g f + \tfrac12 \rho C_x A v^2\right), \qquad m_э = m(1+\delta)
$$

<div id="cd-app" class="lab-app">
  <div class="lab-controls">
    <label>Масса с водителем, кг <input id="cd-m" type="number" value="1030" step="10"></label>
    <label>CₓA, м² <input id="cd-cxa" type="number" value="0.99" step="0.01"></label>
    <label>f <input id="cd-f" type="number" value="0.015" step="0.001"></label>
    <label>Плотность воздуха ρ, кг/м³ <input id="cd-rho" type="number" value="1.2" step="0.01"></label>
    <label>Вращающиеся массы δ <input id="cd-delta" type="number" value="0.03" step="0.005"></label>
  </div>
  <svg id="cd-plot" viewBox="0 0 420 240" class="lab-plot wide"></svg>
  <table class="lab-table"><thead><tr><th>Интервал, км/ч</th><th>Время, с</th><th>Путь, м</th></tr></thead><tbody id="cd-table"></tbody></table>
</div>

По умолчанию стоят данные эталона ВАЗ-2101 из первой книги: со 100 до 80 км/ч он должен катиться около 11,3 с. Измените CₓA на 10 % — и посмотрите, какой интервал чувствует это сильнее.

<script src="../../assets/js/coastdown.js"></script>
