# Анимация: кривошипно-шатунный механизм

Механизм мотора ВАЗ-2101: радиус кривошипа $r = 33$ мм (ход 66 мм), шатун $L = 136$ мм, $\lambda = r/L \approx 0{,}243$. Это глава 1 первой книги, только теперь механизм можно покрутить. Здесь же отрабатывается приём, которым в части V будем проверять свой мотор.

<div id="crank-app" class="lab-app">
  <div class="lab-controls">
    <label>Обороты, об/мин: <b id="rpm-val">5600</b>
      <input id="rpm" type="range" min="800" max="7000" step="100" value="5600"></label>
    <label>Длина шатуна, мм: <b id="rod-val">136</b>
      <input id="rod" type="range" min="100" max="200" step="1" value="136"></label>
    <label>Замедление анимации: <b id="slow-val">×200</b>
      <input id="slow" type="range" min="50" max="1000" step="50" value="200"></label>
    <button id="pause" class="md-button">Пауза</button>
  </div>
  <div class="lab-row">
    <svg id="crank-svg" viewBox="-130 -520 260 600" class="lab-mech"></svg>
    <svg id="crank-plot" viewBox="0 0 400 260" class="lab-plot"></svg>
  </div>
  <div class="lab-readout" id="crank-readout"></div>
</div>

## Формулы

Перемещение поршня от верхней мёртвой точки и его ускорение (приближение с точностью до $\lambda^2$):

$$
x = r\left(1-\cos\varphi\right) + \frac{\lambda r}{4}\left(1-\cos 2\varphi\right), \qquad
a = r\omega^2\left(\cos\varphi + \lambda\cos 2\varphi\right)
$$

В верхней мёртвой точке $a = r\omega^2(1+\lambda)$. При 5600 об/мин это около 14 100 м/с², как и в первой книге. Попробуйте укоротить шатун ползунком: $\lambda$ растёт, ускорение в ВМТ растёт, а в НМТ падает. Именно поэтому короткий шатун тяжелее уравновесить (гл. 6 первой книги).

<script src="../../assets/js/crank.js"></script>
