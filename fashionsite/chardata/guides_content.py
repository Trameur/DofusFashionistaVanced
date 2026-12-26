# -*- coding: utf-8 -*-
"""Guide content per slug and language: title, description and HTML body."""
from __future__ import annotations

ORDER = ['getting-started', 'beginner-mistakes', 'choosing-your-class', 'which-element-for-my-class', 'what-to-wear-at-each-level', 'how-it-works', 'stats-explained', 'critical-hits', 'scrolls-and-characteristics', 'ap-mp-range-caps', 'tuning-your-weights', 'game-modes', 'reading-an-item', 'set-bonuses', 'dofus-and-trophies', 'understanding-your-solution', 'mono-vs-multi-element', 'resistance-explained', 'monster-weaknesses', 'vitality-and-hp', 'gearing-up', 'comparing-builds', 'forgemagie-planning', 'crafting-and-professions', 'prospecting-and-drops', 'pets-mounts-and-shields', 'building-on-a-budget', 'inventory-and-your-own-rolls', 'gearing-a-healer',
         'best-turn-damage', 'transcendence-runes', 'pvp-resistance',
         'versions-explained', 'lock-and-dodge']


import logging
import os
import pathlib
import re
import sqlite3
import weakref
from itertools import zip_longest

from fashionistapulp.game_versions import (DEFAULT_VERSION, GAME_VERSIONS, get_game_version, main_game,
                                           main_of, version_keys)

from chardata import readable_versions
from chardata.data_versions import indexed_version, indexed_versions, steps_aside
from chardata.guide_element_text import ELEMENT_GUIDE
from chardata.guide_level_text import LEVEL_GUIDE
from chardata.guide_tables import fill_element_figures, fill_level_figures
from chardata.guides_slugs import GUIDE_SLUGS
from chardata.templatetags.head_title import TITLE_LIMIT

logger = logging.getLogger(__name__)

GUIDES = {
    'which-element-for-my-class': ELEMENT_GUIDE,
    'what-to-wear-at-each-level': LEVEL_GUIDE,
    # ------------------------------------------------------------------ #
    # No lock or dodge in Retro
    'lock-and-dodge': {
        'published': '2026-08-22',
        'version_groups': {'retro': 'retro', 'touch': 'touch'},
        'i18n_by_group': {
            'modern': {
                'en': {
                    'title': 'Lock and dodge: what the gear really gives',
                    'desc': 'Counted on the [[version]] catalogue: [[count:lock]] items carry lock, [[count:dodge]] carry dodge, [[count:-dodge]] take it away. What to plan and check.',
                    'lead': 'Lock keeps an enemy beside you, dodge gets you out. Both are ordinary lines on ordinary gear, and the catalogue is far less generous with them than people assume.',
                    'body': '''
<h2>What the check actually is</h2>
<p>When you try to leave a cell next to an enemy, the game compares your <strong>dodge</strong> against their <strong>lock</strong>. Fail and the escape costs you movement points, then action points once the movement is gone. Nobody is ever fully locked or fully free: it is a comparison between two numbers, so a point of lock is only worth what the people you fight put into dodge.</p>
<p>That is why the two stats belong in the same guide. Building lock without knowing what dodge is available is building against a number you never looked at.</p>

<h2>What the catalogue gives, counted</h2>
<p>We counted every item in the [[version]] database: <strong>[[count:lock]] carry lock</strong> and <strong>[[count:dodge]] carry dodge</strong>. That sounds like plenty until you look at the sizes.</p>
<ul>
<li>On the gear you <strong>wear</strong>, lock stops at <strong>+[[top:lock:worn]]</strong> and dodge at <strong>+[[top:dodge:worn]]</strong>.</li>
<li>The Dofus and trophy slots carry the biggest lines: <strong>+[[top:lock:dofus]] lock</strong> ([[top-names:lock:dofus]]) and <strong>+[[top:dodge:dofus]] dodge</strong> ([[top-names:dodge:dofus]]).</li>
<li>Pets are the outlier on both sides, at <strong>+[[top:lock:pet]]</strong>.</li>
</ul>
<p>So a serious lock build is assembled from many small lines, not from two big ones. Read our guide on <a href="/guides/reading-an-item/">reading an item</a> if those numbers on a tooltip do not mean much to you yet, and the guide on <a href="/guides/dofus-and-trophies/">dofuses and trophies</a> for the slots that carry the largest of them.</p>

<h2>The lines that take it away</h2>
<p>This is the part players miss. <strong>[[count:-lock]] items remove lock and [[count:-dodge]] remove dodge</strong>, and the negatives are bigger than the positives: the biggest loss is <strong>[[top:-dodge:nopet]] dodge</strong> ([[top-names:-dodge:nopet]]), against a best case of +[[top:dodge:nopet]].</p>
<p>If you never asked for dodge, nothing warned you that a single piece was quietly taking more of it than any item in the game could give back. Set a minimum and the optimizer has to respect it; leave it unset and it is free to spend that number on something else.</p>

<h2>You will rarely get both</h2>
<p>Only <strong>[[count:lock+dodge]] items in the whole [[version]] catalogue give lock and dodge at once</strong>. The two are treated as opposite intentions, and gear is built that way. Decide which side of the check you want to win before you start, because trying to hold both usually means holding neither.</p>

<h2>How to ask for it</h2>
<p>Put a minimum on Lock or on Dodge in your build and let the solver find the pieces. It searches the whole catalogue at once, which is exactly the job you do not want to do by hand across [[count:lock]] items. <a href="/setup/">Start a build</a> and set the minimum before you look at the result.</p>
<p>One warning if you play more than one version: these numbers are [[version]]'s. Outside pets, Dofus Touch stops at +[[top:lock:nopet:touch]] lock and +[[top:dodge:nopet:touch]] dodge, and on Dofus Retro no item carries them at all: Agility decides tackling there. Our guide on <a href="/guides/versions-explained/">the versions</a> explains why advice does not travel between them.</p>
''',
                },
                'fr': {
                    'title': 'Tacle et fuite : ce que l\'équipement donne vraiment',
                    'desc': 'Sur le catalogue [[version]], [[count:lock]] objets donnent du tacle, [[count:dodge]] de la fuite et [[count:-dodge]] en retirent. Quoi prévoir, quoi vérifier.',
                    'lead': 'Le tacle retient un ennemi contre toi, la fuite te fait sortir. Ce sont deux lignes ordinaires sur de l\'équipement ordinaire, et le catalogue est bien moins généreux qu\'on ne le croit.',
                    'body': '''
<h2>Ce que le jeu compare vraiment</h2>
<p>Quand tu quittes une case adjacente à un ennemi, le jeu oppose ta <strong>fuite</strong> à son <strong>tacle</strong>. Si tu rates, sortir te coûte des points de mouvement, puis des points d'action une fois les PM épuisés. Personne n'est jamais totalement taclé ni totalement libre : c'est une comparaison entre deux nombres, donc un point de tacle ne vaut que ce que les gens d'en face mettent en fuite.</p>
<p>C'est pour ça que les deux stats tiennent dans le même guide. Monter du tacle sans savoir ce que la fuite peut atteindre, c'est se préparer contre un chiffre qu'on n'a jamais regardé.</p>

<h2>Ce que le catalogue donne, compté</h2>
<p>Nous avons compté chaque objet de la base [[version]] : <strong>[[count:lock]] portent du tacle</strong> et <strong>[[count:dodge]] de la fuite</strong>. Ça paraît beaucoup, jusqu'à ce qu'on regarde les montants.</p>
<ul>
<li>Sur l'équipement <strong>porté</strong>, le tacle plafonne à <strong>+[[top:lock:worn]]</strong> et la fuite à <strong>+[[top:dodge:worn]]</strong>.</li>
<li>Les plus grosses lignes sont dans les emplacements de dofus et de trophées : <strong>+[[top:lock:dofus]] de tacle</strong> ([[top-names:lock:dofus]]) et <strong>+[[top:dodge:dofus]] de fuite</strong> ([[top-names:dodge:dofus]]).</li>
<li>Les familiers font exception des deux côtés, à <strong>+[[top:lock:pet]]</strong>.</li>
</ul>
<p>Un vrai build tacle s'assemble donc à partir de beaucoup de petites lignes, pas de deux grosses. Lis notre guide sur <a href="/guides/reading-an-item/">la lecture d'un objet</a> si ces chiffres sur une infobulle ne te parlent pas encore, et celui sur <a href="/guides/dofus-and-trophies/">les dofus et les trophées</a> pour les emplacements qui portent les plus grosses.</p>

<h2>Les lignes qui en retirent</h2>
<p>C'est la partie qu'on oublie. <strong>[[count:-lock]] objets retirent du tacle et [[count:-dodge]] de la fuite</strong>, et les négatifs sont plus gros que les positifs : la plus grosse perte est de <strong>[[top:-dodge:nopet]] de fuite</strong> ([[top-names:-dodge:nopet]]), face à un meilleur cas de +[[top:dodge:nopet]].</p>
<p>Si tu n'as jamais demandé de fuite, rien ne t'a prévenu qu'une seule pièce t'en prenait discrètement plus que n'importe quel objet du jeu ne peut t'en rendre. Pose un minimum et l'optimiseur doit le respecter ; laisse-le vide et il est libre de dépenser ce chiffre ailleurs.</p>

<h2>Tu auras rarement les deux</h2>
<p>Seuls <strong>[[count:lock+dodge]] objets de tout le catalogue [[version]] donnent du tacle et de la fuite en même temps</strong>. Le jeu traite les deux comme des intentions opposées, et l'équipement est construit comme ça. Choisis de quel côté de la comparaison tu veux gagner avant de commencer, parce que vouloir tenir les deux revient le plus souvent à ne tenir ni l'un ni l'autre.</p>

<h2>Comment le demander</h2>
<p>Mets un minimum sur Tacle ou sur Fuite dans ton build et laisse le solveur trouver les pièces. Il fouille tout le catalogue d'un coup, ce qui est exactement le travail que tu n'as pas envie de faire à la main sur [[count:lock]] objets. <a href="/setup/">Commence un build</a> et pose le minimum avant de regarder le résultat.</p>
<p>Un avertissement si tu joues sur plusieurs versions : ces chiffres sont ceux de [[version]]. Hors familiers, Dofus Touch s'arrête à +[[top:lock:nopet:touch]] de tacle et +[[top:dodge:nopet:touch]] de fuite, et sur Dofus Retro aucun objet n'en porte : c'est l'Agilité qui y décide du tacle. Notre guide sur <a href="/guides/versions-explained/">les versions</a> explique pourquoi les conseils ne voyagent pas de l'une à l'autre.</p>
''',
                },
                'es': {
                    'title': 'Placaje y huida: lo que el equipo da de verdad',
                    'desc': 'Contado en el catálogo de [[version]]: [[count:lock]] objetos dan placaje, [[count:dodge]] dan huida y [[count:-dodge]] la quitan. Qué planear y comprobar.',
                    'lead': 'El placaje retiene a un enemigo a tu lado, la huida te saca de ahí. Son líneas corrientes en equipo corriente, y el catálogo es mucho menos generoso de lo que se cree.',
                    'body': '''
<h2>Qué compara el juego</h2>
<p>Cuando intentas dejar una casilla contigua a un enemigo, el juego enfrenta tu <strong>huida</strong> a su <strong>placaje</strong>. Si fallas, salir te cuesta puntos de movimiento y, una vez agotados, puntos de acción. Nadie está nunca del todo placado ni del todo libre: es una comparación entre dos números, así que un punto de placaje vale lo que los demás pongan en huida.</p>
<p>Por eso las dos características van en la misma guía. Subir placaje sin saber cuánta huida existe es prepararse contra una cifra que nunca miraste.</p>

<h2>Lo que da el catálogo, contado</h2>
<p>Contamos cada objeto de la base de [[version]]: <strong>[[count:lock]] llevan placaje</strong> y <strong>[[count:dodge]] llevan huida</strong>. Parece mucho hasta que miras las cantidades.</p>
<ul>
<li>En el equipo <strong>que llevas puesto</strong>, el placaje se queda en <strong>+[[top:lock:worn]]</strong> y la huida en <strong>+[[top:dodge:worn]]</strong>.</li>
<li>Las líneas más grandes están en las ranuras de dofus y trofeos: <strong>+[[top:lock:dofus]] de placaje</strong> ([[top-names:lock:dofus]]) y <strong>+[[top:dodge:dofus]] de huida</strong> ([[top-names:dodge:dofus]]).</li>
<li>Las mascotas son la excepción por ambos lados, con <strong>+[[top:lock:pet]]</strong>.</li>
</ul>
<p>Un build de placaje serio se arma con muchas líneas pequeñas, no con dos grandes. Lee nuestra guía sobre <a href="/guides/reading-an-item/">leer un objeto</a> si esas cifras aún no te dicen nada, y la de <a href="/guides/dofus-and-trophies/">dofus y trofeos</a> para las ranuras que llevan las mayores.</p>

<h2>Las líneas que lo quitan</h2>
<p>Esta es la parte que se pasa por alto. <strong>[[count:-lock]] objetos quitan placaje y [[count:-dodge]] quitan huida</strong>, y los negativos son mayores que los positivos: la mayor pérdida es de <strong>[[top:-dodge:nopet]] de huida</strong> ([[top-names:-dodge:nopet]]), frente a un máximo de +[[top:dodge:nopet]].</p>
<p>Si nunca pediste huida, nada te avisó de que una sola pieza te quitaba en silencio más de la que cualquier objeto del juego puede devolverte. Pon un mínimo y el optimizador tiene que respetarlo; déjalo vacío y podrá gastar esa cifra en otra cosa.</p>

<h2>Rara vez tendrás las dos</h2>
<p>Solo <strong>[[count:lock+dodge]] objetos de todo el catálogo de [[version]] dan placaje y huida a la vez</strong>. El juego las trata como intenciones opuestas y el equipo está hecho así. Decide de qué lado de la comparación quieres ganar antes de empezar, porque querer las dos suele acabar sin ninguna.</p>

<h2>Cómo pedirlo</h2>
<p>Pon un mínimo en Placaje o en Huida y deja que el solver encuentre las piezas. Recorre el catálogo entero de una vez, que es justo el trabajo que no quieres hacer a mano sobre [[count:lock]] objetos. <a href="/setup/">Empieza un build</a> y fija el mínimo antes de mirar el resultado.</p>
<p>Un aviso si juegas en varias versiones: estas cifras son las de [[version]]. Fuera de las mascotas, Dofus Touch se queda en +[[top:lock:nopet:touch]] de placaje y +[[top:dodge:nopet:touch]] de huida, y en Dofus Retro ningún objeto lleva esas líneas: allí la Agilidad decide el placaje. Nuestra guía sobre <a href="/guides/versions-explained/">las versiones</a> explica por qué los consejos no viajan entre ellas.</p>
''',
                },
                'pt': {
                    'title': 'Bloqueio e fuga: o que o equipamento dá mesmo',
                    'desc': 'Contado no catálogo do [[version]]: [[count:lock]] itens dão bloqueio, [[count:dodge]] dão fuga e [[count:-dodge]] tiram. O que planejar e conferir.',
                    'lead': 'O bloqueio segura um inimigo ao seu lado, a fuga tira você de lá. São linhas comuns em equipamento comum, e o catálogo é bem menos generoso do que se imagina.',
                    'body': '''
<h2>O que o jogo compara</h2>
<p>Quando você tenta deixar uma célula vizinha a um inimigo, o jogo opõe a sua <strong>fuga</strong> ao <strong>bloqueio</strong> dele. Se falhar, sair custa pontos de movimento e, depois que eles acabam, pontos de ação. Ninguém fica totalmente bloqueado nem totalmente livre: é uma comparação entre dois números, então um ponto de bloqueio vale o que os outros colocarem em fuga.</p>
<p>É por isso que as duas estatísticas cabem no mesmo guia. Subir bloqueio sem saber quanta fuga existe é se preparar contra um número que você nunca olhou.</p>

<h2>O que o catálogo dá, contado</h2>
<p>Contamos cada item da base do [[version]]: <strong>[[count:lock]] têm bloqueio</strong> e <strong>[[count:dodge]] têm fuga</strong>. Parece muito até você olhar os valores.</p>
<ul>
<li>No equipamento que você <strong>veste</strong>, o bloqueio para em <strong>+[[top:lock:worn]]</strong> e a fuga em <strong>+[[top:dodge:worn]]</strong>.</li>
<li>As maiores linhas ficam nos espaços de dofus e troféus: <strong>+[[top:lock:dofus]] de bloqueio</strong> ([[top-names:lock:dofus]]) e <strong>+[[top:dodge:dofus]] de fuga</strong> ([[top-names:dodge:dofus]]).</li>
<li>Os mascotes são a exceção dos dois lados, com <strong>+[[top:lock:pet]]</strong>.</li>
</ul>
<p>Um build de bloqueio sério é montado com muitas linhas pequenas, não com duas grandes. Leia nosso guia sobre <a href="/guides/reading-an-item/">ler um item</a> se esses números ainda não dizem nada, e o de <a href="/guides/dofus-and-trophies/">dofus e troféus</a> para os espaços que carregam as maiores.</p>

<h2>As linhas que tiram</h2>
<p>Essa é a parte que passa despercebida. <strong>[[count:-lock]] itens tiram bloqueio e [[count:-dodge]] tiram fuga</strong>, e os negativos são maiores que os positivos: a maior perda é de <strong>[[top:-dodge:nopet]] de fuga</strong> ([[top-names:-dodge:nopet]]), contra um máximo de +[[top:dodge:nopet]].</p>
<p>Se você nunca pediu fuga, nada avisou que uma única peça estava tirando em silêncio mais do que qualquer item do jogo consegue devolver. Ponha um mínimo e o otimizador precisa respeitá-lo; deixe vazio e ele fica livre para gastar esse número em outra coisa.</p>

<h2>Você raramente terá as duas</h2>
<p>Apenas <strong>[[count:lock+dodge]] itens de todo o catálogo do [[version]] dão bloqueio e fuga ao mesmo tempo</strong>. O jogo trata as duas como intenções opostas, e o equipamento é feito assim. Decida de que lado da comparação você quer vencer antes de começar, porque querer as duas costuma terminar sem nenhuma.</p>

<h2>Como pedir</h2>
<p>Coloque um mínimo em Bloqueio ou em Fuga e deixe o solver achar as peças. Ele varre o catálogo inteiro de uma vez, que é exatamente o trabalho que você não quer fazer à mão em [[count:lock]] itens. <a href="/setup/">Comece um build</a> e defina o mínimo antes de olhar o resultado.</p>
<p>Um aviso se você joga em mais de uma versão: estes números são do [[version]]. Fora os mascotes, o Dofus Touch para em +[[top:lock:nopet:touch]] de bloqueio e +[[top:dodge:nopet:touch]] de fuga, e no Dofus Retro nenhum item traz essas linhas: lá a Agilidade decide o bloqueio. Nosso guia sobre <a href="/guides/versions-explained/">as versões</a> explica por que os conselhos não viajam entre elas.</p>
''',
                },
                'de': {
                    'title': 'Blocken und Ausweichen: was die Ausrüstung gibt',
                    'desc': 'Im Katalog von [[version]] gezählt: [[count:lock]] Teile geben Blocken, [[count:dodge]] Ausweichen und [[count:-dodge]] nehmen es weg. Worauf du achten musst.',
                    'lead': 'Blocken hält einen Gegner neben dir fest, Ausweichen bringt dich heraus. Beides sind gewöhnliche Zeilen auf gewöhnlicher Ausrüstung, und der Katalog ist damit viel sparsamer als gedacht.',
                    'body': '''
<h2>Was das Spiel wirklich vergleicht</h2>
<p>Wenn du ein Feld neben einem Gegner verlassen willst, stellt das Spiel dein <strong>Ausweichen</strong> gegen sein <strong>Blocken</strong>. Misslingt es, kostet dich der Ausbruch Bewegungspunkte und danach Aktionspunkte. Niemand ist je ganz geblockt oder ganz frei: es ist ein Vergleich zweier Zahlen, also ist ein Punkt Blocken nur so viel wert, wie die anderen in Ausweichen stecken.</p>
<p>Deshalb gehören die beiden Werte in denselben Guide. Auf Blocken zu bauen, ohne zu wissen, wie hoch Ausweichen überhaupt gehen kann, heißt gegen eine Zahl zu planen, die du nie angesehen hast.</p>

<h2>Was der Katalog hergibt, gezählt</h2>
<p>Wir haben jeden Gegenstand der Datenbank von [[version]] gezählt: <strong>[[count:lock]] tragen Blocken</strong>, <strong>[[count:dodge]] tragen Ausweichen</strong>. Das klingt nach viel, bis man die Höhe ansieht.</p>
<ul>
<li>Auf <strong>getragener</strong> Ausrüstung endet Blocken bei <strong>+[[top:lock:worn]]</strong> und Ausweichen bei <strong>+[[top:dodge:worn]]</strong>.</li>
<li>Die größten Zeilen liegen auf den Dofus- und Trophäenplätzen: <strong>+[[top:lock:dofus]] Blocken</strong> ([[top-names:lock:dofus]]) und <strong>+[[top:dodge:dofus]] Ausweichen</strong> ([[top-names:dodge:dofus]]).</li>
<li>Vertraute sind auf beiden Seiten die Ausnahme, mit <strong>+[[top:lock:pet]]</strong>.</li>
</ul>
<p>Ein ernst gemeinter Blocken-Build entsteht also aus vielen kleinen Zeilen, nicht aus zwei großen. Lies unseren Guide zum <a href="/guides/reading-an-item/">Lesen eines Gegenstands</a>, falls dir diese Zahlen noch wenig sagen, und den zu <a href="/guides/dofus-and-trophies/">Dofus und Trophäen</a> für die Plätze mit den größten davon.</p>

<h2>Die Zeilen, die es wegnehmen</h2>
<p>Das übersehen die meisten. <strong>[[count:-lock]] Gegenstände nehmen Blocken und [[count:-dodge]] nehmen Ausweichen</strong>, und die Minuswerte sind größer als die Pluswerte: Der größte Verlust beträgt <strong>[[top:-dodge:nopet]] Ausweichen</strong> ([[top-names:-dodge:nopet]]), gegen bestenfalls +[[top:dodge:nopet]].</p>
<p>Wenn du nie nach Ausweichen gefragt hast, hat dich nichts gewarnt, dass ein einziges Teil dir still mehr davon nimmt, als irgendein Gegenstand im Spiel zurückgeben kann. Setz ein Minimum, dann muss der Optimierer es einhalten; lass es leer, und er darf diese Zahl anderswo ausgeben.</p>

<h2>Beides bekommst du selten</h2>
<p>Nur <strong>[[count:lock+dodge]] Gegenstände im ganzen Katalog von [[version]] geben Blocken und Ausweichen zugleich</strong>. Das Spiel behandelt sie als gegensätzliche Absichten, und die Ausrüstung ist so gebaut. Entscheide vorher, welche Seite des Vergleichs du gewinnen willst, denn wer beides halten will, hält meist keines von beiden.</p>

<h2>Wie du danach fragst</h2>
<p>Setz ein Minimum auf Blocken oder auf Ausweichen und lass den Solver die Teile finden. Er durchsucht den ganzen Katalog auf einmal, genau die Arbeit, die du bei [[count:lock]] Gegenständen nicht von Hand machen willst. <a href="/setup/">Starte einen Build</a> und setz das Minimum, bevor du auf das Ergebnis schaust.</p>
<p>Ein Hinweis, falls du mehrere Versionen spielst: das sind die Zahlen von [[version]]. Abgesehen von Vertrauten endet Dofus Touch bei +[[top:lock:nopet:touch]] Blocken und +[[top:dodge:nopet:touch]] Ausweichen, und auf Dofus Retro trägt kein Gegenstand diese Zeilen: dort entscheidet die Flinkheit über das Blocken. Unser Guide zu <a href="/guides/versions-explained/">den Versionen</a> erklärt, warum Ratschläge nicht zwischen ihnen wandern.</p>
''',
                },
            },
            'touch': {
                'en': {
                    'title': 'Lock and dodge on Dofus Touch: trophies and pets set the ceiling',
                    'desc': 'On Touch, [[count:lock]] items carry lock and [[count:dodge]] dodge. Outside pets, lock stops at +[[top:lock:nopet]] and dodge at +[[top:dodge:nopet]].',
                    'lead': 'Touch has both stats, but its worn gear gives less dodge than [[version:dofus3]], and outside pets the biggest lines are trophies rather than gear you wear.',
                    'body': '''
<h2>The same check, a different catalogue</h2>
<p>Leaving a cell next to an enemy puts your <strong>dodge</strong> against their <strong>lock</strong>, and failing costs you movement points and then action points. That part works as it does on the modern versions. The numbers do not.</p>

<h2>What the catalogue gives, counted</h2>
<p>We counted every item in the Touch database: <strong>[[count:lock]] carry lock</strong> and <strong>[[count:dodge]] carry dodge</strong>.</p>
<ul>
<li>On the gear you <strong>wear</strong>, lock stops at <strong>+[[top:lock:worn]]</strong> ([[top-names:lock:worn]]) and dodge at <strong>+[[top:dodge:worn]]</strong>.</li>
<li>The trophies go further: <strong>+[[top:lock:dofus]] lock</strong> ([[top-names:lock:dofus]]) and <strong>+[[top:dodge:dofus]] dodge</strong> ([[top-names:dodge:dofus]]).</li>
<li>Pets top both: <strong>+[[top:lock:pet]] lock</strong> and <strong>+[[top:dodge:pet]] dodge</strong>.</li>
</ul>
<p>[[version:dofus3]] is another game here: its worn gear reaches <strong>+[[top:dodge:worn:dofus3]] dodge</strong> where Touch stops at +[[top:dodge:worn]]. A guide that tells you to aim for [[version:dofus3]] numbers on Touch is quoting a version you are not playing.</p>

<h2>Trophies decide this fight</h2>
<p>Outside pets, trophies carry the biggest lines on Touch.[[if:13750]] Many of them cut both ways: a [[name:13750]] gives <strong>[[lines:13750]]</strong>.[[/if]] Our guide on <a href="/guides/dofus-and-trophies/">dofuses and trophies</a> covers how those slots work.</p>
<p>Only <strong>[[count:lock+dodge]] Touch items give lock and dodge at once</strong>, so here too you are choosing a side rather than covering both.</p>

<h2>The lines that take it away</h2>
<p><strong>[[count:-lock]] items remove lock and [[count:-dodge]] remove dodge</strong>, and the biggest losses are <strong>[[top:-lock:all]] lock</strong> and <strong>[[top:-dodge:all]] dodge</strong>. If you never asked for either, nothing stops a piece from quietly taking it away: set a minimum and the optimizer has to respect it.</p>

<h2>How to ask for it</h2>
<p>Set a minimum on Lock or Dodge and let the solver pick from the Touch catalogue rather than from someone else's. <a href="/touch/setup/">Start a Touch build</a> and set it before you read the result. Our guide on <a href="/guides/versions-explained/">the versions</a> explains why the two catalogues drifted apart.</p>
''',
                },
                'fr': {
                    'title': 'Tacle et fuite sur Dofus Touch : trophées et familiers fixent le plafond',
                    'desc': '[[count:lock]] objets Touch ont du tacle, [[count:dodge]] de la fuite. Hors familiers, le tacle plafonne à +[[top:lock:nopet]], la fuite à +[[top:dodge:nopet]].',
                    'lead': 'Touch a bien les deux stats, mais son équipement porté donne moins de fuite que [[version:dofus3]], et hors familiers les plus grosses lignes sont des trophées, pas de l\'équipement porté.',
                    'body': '''
<h2>La même comparaison, un autre catalogue</h2>
<p>Quitter une case adjacente à un ennemi oppose ta <strong>fuite</strong> à son <strong>tacle</strong>, et un échec te coûte des points de mouvement puis des points d'action. Ça, ça marche comme sur les versions modernes. Les chiffres, non.</p>

<h2>Ce que le catalogue donne, compté</h2>
<p>Nous avons compté chaque objet de la base Touch : <strong>[[count:lock]] portent du tacle</strong> et <strong>[[count:dodge]] de la fuite</strong>.</p>
<ul>
<li>Sur l'équipement <strong>porté</strong>, le tacle plafonne à <strong>+[[top:lock:worn]]</strong> ([[top-names:lock:worn]]) et la fuite à <strong>+[[top:dodge:worn]]</strong>.</li>
<li>Les trophées vont plus loin : <strong>+[[top:lock:dofus]] de tacle</strong> ([[top-names:lock:dofus]]) et <strong>+[[top:dodge:dofus]] de fuite</strong> ([[top-names:dodge:dofus]]).</li>
<li>Les familiers passent devant tout le monde : <strong>+[[top:lock:pet]] de tacle</strong> et <strong>+[[top:dodge:pet]] de fuite</strong>.</li>
</ul>
<p>[[version:dofus3]] est un autre jeu sur ce point : son équipement porté monte à <strong>+[[top:dodge:worn:dofus3]] de fuite</strong>, là où Touch s'arrête à +[[top:dodge:worn]]. Un guide qui te dit de viser les chiffres de [[version:dofus3]] sur Touch cite une version que tu ne joues pas.</p>

<h2>Les trophées décident</h2>
<p>Hors familiers, ce sont les trophées qui portent les plus grosses lignes sur Touch.[[if:13750]] Beaucoup coupent des deux côtés : un [[name:13750]] donne <strong>[[lines:13750]]</strong>.[[/if]] Notre guide sur <a href="/guides/dofus-and-trophies/">les dofus et les trophées</a> explique comment ces emplacements fonctionnent.</p>
<p>Seuls <strong>[[count:lock+dodge]] objets Touch donnent tacle et fuite en même temps</strong> : là aussi, on choisit un camp plutôt que de couvrir les deux.</p>

<h2>Les lignes qui en retirent</h2>
<p><strong>[[count:-lock]] objets retirent du tacle et [[count:-dodge]] de la fuite</strong>, et les plus grosses pertes sont de <strong>[[top:-lock:all]] de tacle</strong> et <strong>[[top:-dodge:all]] de fuite</strong>. Si tu n'as demandé ni l'un ni l'autre, rien n'empêche une pièce de t'en retirer en douce : pose un minimum et l'optimiseur doit le respecter.</p>

<h2>Comment le demander</h2>
<p>Pose un minimum sur Tacle ou sur Fuite et laisse le solveur choisir dans le catalogue Touch, pas dans celui d'une autre version. <a href="/touch/setup/">Commence un build Touch</a> et pose-le avant de lire le résultat. Notre guide sur <a href="/guides/versions-explained/">les versions</a> explique pourquoi les deux catalogues ont divergé.</p>
''',
                },
                'es': {
                    'title': 'Placaje y huida en Dofus Touch: trofeos y mascotas marcan el techo',
                    'desc': 'En Touch, [[count:lock]] objetos dan placaje y [[count:dodge]] huida. Sin mascotas, el placaje llega a +[[top:lock:nopet]] y la huida a +[[top:dodge:nopet]].',
                    'lead': 'Touch tiene las dos características, pero su equipo puesto da menos huida que [[version:dofus3]], y sin contar mascotas las líneas mayores son trofeos, no equipo que se lleva puesto.',
                    'body': '''
<h2>La misma comparación, otro catálogo</h2>
<p>Salir de una casilla contigua a un enemigo enfrenta tu <strong>huida</strong> a su <strong>placaje</strong>, y fallar cuesta puntos de movimiento y luego de acción. Eso funciona igual que en las versiones modernas. Las cifras no.</p>

<h2>Lo que da el catálogo, contado</h2>
<p>Contamos cada objeto de la base de Touch: <strong>[[count:lock]] llevan placaje</strong> y <strong>[[count:dodge]] llevan huida</strong>.</p>
<ul>
<li>En el equipo <strong>que llevas puesto</strong>, el placaje se queda en <strong>+[[top:lock:worn]]</strong> ([[top-names:lock:worn]]) y la huida en <strong>+[[top:dodge:worn]]</strong>.</li>
<li>Los trofeos llegan más lejos: <strong>+[[top:lock:dofus]] de placaje</strong> ([[top-names:lock:dofus]]) y <strong>+[[top:dodge:dofus]] de huida</strong> ([[top-names:dodge:dofus]]).</li>
<li>Las mascotas superan a todo: <strong>+[[top:lock:pet]] de placaje</strong> y <strong>+[[top:dodge:pet]] de huida</strong>.</li>
</ul>
<p>[[version:dofus3]] es otro juego en esto: su equipo llega a <strong>+[[top:dodge:worn:dofus3]] de huida</strong>, donde Touch se queda en +[[top:dodge:worn]]. Una guía que te diga que apuntes a las cifras de [[version:dofus3]] en Touch está citando una versión que no juegas.</p>

<h2>Los trofeos deciden</h2>
<p>Sin contar mascotas, en Touch los trofeos llevan las líneas mayores.[[if:13750]] Muchos cortan por los dos lados: un [[name:13750]] da <strong>[[lines:13750]]</strong>.[[/if]] Nuestra guía sobre <a href="/guides/dofus-and-trophies/">dofus y trofeos</a> explica cómo funcionan esas ranuras.</p>
<p>Solo <strong>[[count:lock+dodge]] objetos de Touch dan placaje y huida a la vez</strong>: también aquí se elige bando en vez de cubrir los dos.</p>

<h2>Las líneas que lo quitan</h2>
<p><strong>[[count:-lock]] objetos quitan placaje y [[count:-dodge]] quitan huida</strong>, y las mayores pérdidas son de <strong>[[top:-lock:all]] de placaje</strong> y <strong>[[top:-dodge:all]] de huida</strong>. Si no pediste ninguna de las dos, nada impide que una pieza te la quite en silencio: pon un mínimo y el optimizador tiene que respetarlo.</p>

<h2>Cómo pedirlo</h2>
<p>Pon un mínimo en Placaje o en Huida y deja que el solver elija del catálogo de Touch y no del de otra versión. <a href="/touch/setup/">Empieza un build de Touch</a> y fíjalo antes de leer el resultado. Nuestra guía sobre <a href="/guides/versions-explained/">las versiones</a> explica por qué los dos catálogos se separaron.</p>
''',
                },
                'pt': {
                    'title': 'Bloqueio e fuga no Dofus Touch: troféus e mascotes definem o teto',
                    'desc': 'No Touch, [[count:lock]] itens dão bloqueio e [[count:dodge]] fuga. Sem mascotes, o bloqueio para em +[[top:lock:nopet]] e a fuga em +[[top:dodge:nopet]].',
                    'lead': 'O Touch tem as duas estatísticas, mas o equipamento vestido dele dá menos fuga que o [[version:dofus3]], e fora os mascotes as maiores linhas são troféus, não equipamento vestido.',
                    'body': '''
<h2>A mesma comparação, outro catálogo</h2>
<p>Sair de uma célula vizinha a um inimigo opõe a sua <strong>fuga</strong> ao <strong>bloqueio</strong> dele, e falhar custa pontos de movimento e depois de ação. Isso funciona como nas versões modernas. Os números, não.</p>

<h2>O que o catálogo dá, contado</h2>
<p>Contamos cada item da base do Touch: <strong>[[count:lock]] têm bloqueio</strong> e <strong>[[count:dodge]] têm fuga</strong>.</p>
<ul>
<li>No equipamento que você <strong>veste</strong>, o bloqueio para em <strong>+[[top:lock:worn]]</strong> ([[top-names:lock:worn]]) e a fuga em <strong>+[[top:dodge:worn]]</strong>.</li>
<li>Os troféus vão mais longe: <strong>+[[top:lock:dofus]] de bloqueio</strong> ([[top-names:lock:dofus]]) e <strong>+[[top:dodge:dofus]] de fuga</strong> ([[top-names:dodge:dofus]]).</li>
<li>Os mascotes passam de tudo: <strong>+[[top:lock:pet]] de bloqueio</strong> e <strong>+[[top:dodge:pet]] de fuga</strong>.</li>
</ul>
<p>O [[version:dofus3]] é outro jogo nisso: o equipamento dele chega a <strong>+[[top:dodge:worn:dofus3]] de fuga</strong>, onde o Touch para em +[[top:dodge:worn]]. Um guia que manda mirar os números do [[version:dofus3]] no Touch está citando uma versão que você não joga.</p>

<h2>Os troféus decidem</h2>
<p>Fora os mascotes, no Touch são os troféus que carregam as maiores linhas.[[if:13750]] Muitos cortam dos dois lados: um [[name:13750]] dá <strong>[[lines:13750]]</strong>.[[/if]] Nosso guia sobre <a href="/guides/dofus-and-trophies/">dofus e troféus</a> explica como esses espaços funcionam.</p>
<p>Apenas <strong>[[count:lock+dodge]] itens do Touch dão bloqueio e fuga ao mesmo tempo</strong>: aqui também se escolhe um lado em vez de cobrir os dois.</p>

<h2>As linhas que tiram</h2>
<p><strong>[[count:-lock]] itens tiram bloqueio e [[count:-dodge]] tiram fuga</strong>, e as maiores perdas são de <strong>[[top:-lock:all]] de bloqueio</strong> e <strong>[[top:-dodge:all]] de fuga</strong>. Se você não pediu nenhum dos dois, nada impede uma peça de tirá-los em silêncio: ponha um mínimo e o otimizador precisa respeitá-lo.</p>

<h2>Como pedir</h2>
<p>Coloque um mínimo em Bloqueio ou em Fuga e deixe o solver escolher no catálogo do Touch, não no de outra versão. <a href="/touch/setup/">Comece um build do Touch</a> e defina antes de ler o resultado. Nosso guia sobre <a href="/guides/versions-explained/">as versões</a> explica por que os dois catálogos se afastaram.</p>
''',
                },
                'de': {
                    'title': 'Blocken und Ausweichen auf Dofus Touch: Trophäen und Vertraute setzen die Grenze',
                    'desc': 'Auf Touch geben [[count:lock]] Teile Blocken, [[count:dodge]] Ausweichen. Ohne Vertraute: Blocken bis +[[top:lock:nopet]], Ausweichen bis +[[top:dodge:nopet]].',
                    'lead': 'Touch hat beide Werte, aber seine getragene Ausrüstung gibt weniger Ausweichen als [[version:dofus3]], und ohne Vertraute sind die größten Zeilen Trophäen statt getragener Ausrüstung.',
                    'body': '''
<h2>Derselbe Vergleich, ein anderer Katalog</h2>
<p>Ein Feld neben einem Gegner zu verlassen stellt dein <strong>Ausweichen</strong> gegen sein <strong>Blocken</strong>, und ein Fehlschlag kostet Bewegungspunkte und danach Aktionspunkte. Das funktioniert wie auf den modernen Versionen. Die Zahlen nicht.</p>

<h2>Was der Katalog hergibt, gezählt</h2>
<p>Wir haben jeden Gegenstand der Touch-Datenbank gezählt: <strong>[[count:lock]] tragen Blocken</strong>, <strong>[[count:dodge]] tragen Ausweichen</strong>.</p>
<ul>
<li>Auf <strong>getragener</strong> Ausrüstung endet Blocken bei <strong>+[[top:lock:worn]]</strong> ([[top-names:lock:worn]]) und Ausweichen bei <strong>+[[top:dodge:worn]]</strong>.</li>
<li>Die Trophäen gehen weiter: <strong>+[[top:lock:dofus]] Blocken</strong> ([[top-names:lock:dofus]]) und <strong>+[[top:dodge:dofus]] Ausweichen</strong> ([[top-names:dodge:dofus]]).</li>
<li>Vertraute übertreffen alles: <strong>+[[top:lock:pet]] Blocken</strong> und <strong>+[[top:dodge:pet]] Ausweichen</strong>.</li>
</ul>
<p>[[version:dofus3]] ist hier ein anderes Spiel: Seine getragene Ausrüstung erreicht <strong>+[[top:dodge:worn:dofus3]] Ausweichen</strong>, wo Touch bei +[[top:dodge:worn]] endet. Ein Guide, der dir auf Touch die Zahlen von [[version:dofus3]] empfiehlt, zitiert eine Version, die du nicht spielst.</p>

<h2>Trophäen entscheiden</h2>
<p>Ohne Vertraute tragen auf Touch die Trophäen die größten Zeilen.[[if:13750]] Viele schneiden nach beiden Seiten: ein [[name:13750]] gibt <strong>[[lines:13750]]</strong>.[[/if]] Unser Guide zu <a href="/guides/dofus-and-trophies/">Dofus und Trophäen</a> erklärt, wie diese Plätze arbeiten.</p>
<p>Nur <strong>[[count:lock+dodge]] Touch-Gegenstände geben Blocken und Ausweichen zugleich</strong>: auch hier wählst du eine Seite, statt beide abzudecken.</p>

<h2>Die Zeilen, die es wegnehmen</h2>
<p><strong>[[count:-lock]] Gegenstände nehmen Blocken und [[count:-dodge]] nehmen Ausweichen</strong>, und die größten Verluste betragen <strong>[[top:-lock:all]] Blocken</strong> und <strong>[[top:-dodge:all]] Ausweichen</strong>. Hast du nach keinem von beiden gefragt, hindert nichts ein Teil daran, es dir still wegzunehmen: Setz ein Minimum, dann muss der Optimierer es einhalten.</p>

<h2>Wie du danach fragst</h2>
<p>Setz ein Minimum auf Blocken oder Ausweichen und lass den Solver aus dem Touch-Katalog wählen, nicht aus dem einer anderen Version. <a href="/touch/setup/">Starte einen Touch-Build</a> und setz es, bevor du das Ergebnis liest. Unser Guide zu <a href="/guides/versions-explained/">den Versionen</a> erklärt, warum die beiden Kataloge auseinandergelaufen sind.</p>
''',
                },
            },
            'retro': {
                'en': {
                    'title': 'Tackling in Dofus Retro comes from Agility',
                    'desc': 'Not one item in the 1.29 catalogue carries a lock or dodge line. The mechanic is still there: Agility decides it, compared against the other character.',
                    'lead': 'Retro has tackling, but nothing sells it to you. There is no line to buy on a hat, only a characteristic to raise.',
                    'body': '''
<h2>No gear carries it: none at all</h2>
<p>We went through the whole Dofus Retro database looking for lock and for dodge, in the items and in the set bonuses, which come from two different sources. The count is <strong>zero everywhere</strong>. Not a hat, not a shield, not a dofus, at any level, and not one set bonus either.</p>
<p>That is worth stating plainly, because a stat carried by three items is merely rare, while a stat carried by none is not something you can shop for.</p>

<h2>But the mechanic exists, and Agility runs it</h2>
<p>Do not read the empty catalogue as an empty mechanic. In 1.29 you can tackle and be tackled, and what decides it is <strong>Agility</strong>, weighed against the Agility of the character opposite you. It is an opposed check between two characteristics rather than two gear lines, which is why no item needs to carry one.</p>
<p>The practical consequence is the opposite of the modern advice: on Retro you do not hunt for lock pieces, you decide how much Agility your build is worth. That is the same characteristic that feeds your Air damage and your critical hits in 1.29, so the decision is rarely about tackling alone.</p>

<h2>What that means when you read a guide</h2>
<p>Any advice about buying your way out of a lock, or stacking small lock lines across seven slots, comes from the modern branch. It does not transfer. If a build tells you to reach a lock figure, check which version it was written for before you spend a kama.</p>
<p>On your build here, the lock and dodge figures come from your Agility for exactly that reason. Our guide on <a href="/guides/ap-mp-range-caps/">action points, movement and range</a> covers the other stats that decide how a Retro turn goes.</p>

<h2>Why the versions differ this much</h2>
<p>1.29 was frozen before the modern branch turned tackling into a pair of stats gear could grant. The mechanic did not arrive later, its price tag did. That is the same reason several other stats you may be looking for are missing here. Our guide on <a href="/guides/versions-explained/">the versions</a> explains which ones, and why copying a build across versions goes wrong.</p>
<p><a href="/retro/setup/">Start a Retro build</a> and the tool will only offer you what 1.29 has.</p>
''',
                },
                'fr': {
                    'title': 'Sur Dofus Retro, le tacle vient de l\'Agilité',
                    'desc': 'Aucun objet du catalogue 1.29 ne porte de ligne de tacle ou de fuite. La mécanique existe pourtant : c\'est l\'Agilité qui la décide, face à celle d\'en face.',
                    'lead': 'Le Retro a bien le tacle, mais personne ne te le vend. Il n\'y a pas de ligne à acheter sur un chapeau, seulement une caractéristique à monter.',
                    'body': '''
<h2>Aucun équipement n\'en porte</h2>
<p>Nous avons parcouru toute la base Dofus Retro à la recherche de tacle et de fuite, dans les objets et dans les bonus de panoplie, qui viennent de deux sources différentes. Le compte est de <strong>zéro partout</strong>. Ni un chapeau, ni un bouclier, ni un dofus, à aucun niveau, et aucun bonus de panoplie non plus.</p>
<p>Ça mérite d'être dit franchement : une stat portée par trois objets est simplement rare, une stat portée par aucun ne s'achète pas.</p>

<h2>Mais la mécanique existe, et c'est l'Agilité qui la mène</h2>
<p>Ne confonds pas catalogue vide et mécanique absente. En 1.29 tu peux tacler et être taclé, et ce qui le décide, c'est l'<strong>Agilité</strong>, mise en balance avec celle du personnage en face. C'est une opposition entre deux caractéristiques et non entre deux lignes d'équipement, et c'est bien pour ça qu'aucun objet n'a besoin d'en porter.</p>
<p>La conséquence pratique est l'inverse du conseil moderne : sur Retro tu ne cherches pas des pièces à tacle, tu décides ce que ton build met en Agilité. C'est la même caractéristique qui nourrit tes dommages Air et tes coups critiques en 1.29, donc la décision se joue rarement sur le seul tacle.</p>

<h2>Ce que ça change quand tu lis un guide</h2>
<p>Tout conseil qui consiste à acheter de quoi sortir d'un tacle, ou à empiler de petites lignes de tacle sur sept emplacements, vient de la branche moderne. Ça ne se transpose pas. Si un build te donne un objectif chiffré de tacle, vérifie pour quelle version il a été écrit avant de dépenser un kama.</p>
<p>Sur ton build ici, les valeurs de tacle et de fuite viennent de ton Agilité, exactement pour cette raison. Notre guide sur <a href="/guides/ap-mp-range-caps/">les points d'action, de mouvement et la portée</a> couvre les autres stats qui décident d'un tour en Retro.</p>

<h2>Pourquoi les versions divergent autant</h2>
<p>1.29 a été figée avant que la branche moderne ne transforme le tacle en deux stats que l'équipement peut donner. Ce n'est pas la mécanique qui est arrivée plus tard, c'est son étiquette de prix. C'est la même raison pour laquelle plusieurs autres stats que tu cherches peut-être manquent ici. Notre guide sur <a href="/guides/versions-explained/">les versions</a> dit lesquelles, et pourquoi recopier un build d'une version à l'autre tourne mal.</p>
<p><a href="/retro/setup/">Commence un build Retro</a> et l'outil ne te proposera que ce que 1.29 possède.</p>
''',
                },
                'es': {
                    'title': 'En Dofus Retro el placaje sale de la Agilidad',
                    'desc': 'Ningún objeto del catálogo de 1.29 lleva una línea de placaje o de huida. La mecánica existe igual: la decide la Agilidad, frente a la del rival.',
                    'lead': 'Retro sí tiene placaje, pero nadie te lo vende. No hay línea que comprar en un sombrero, solo una característica que subir.',
                    'body': '''
<h2>Ningún equipo lo lleva</h2>
<p>Recorrimos toda la base de Dofus Retro buscando placaje y huida, en los objetos y en los bonus de set, que vienen de dos fuentes distintas. La cuenta es <strong>cero en todas partes</strong>. Ni un sombrero, ni un escudo, ni un dofus, a ningún nivel, y ningún bonus de set tampoco.</p>
<p>Vale la pena decirlo claro: una característica que llevan tres objetos es rara, una que no lleva ninguno no se compra.</p>

<h2>Pero la mecánica existe, y la manda la Agilidad</h2>
<p>No confundas catálogo vacío con mecánica ausente. En 1.29 puedes placar y ser placado, y lo decide la <strong>Agilidad</strong>, puesta frente a la del personaje que tienes delante. Es una oposición entre dos características y no entre dos líneas de equipo, y por eso ningún objeto necesita llevarla.</p>
<p>La consecuencia práctica es la contraria del consejo moderno: en Retro no buscas piezas de placaje, decides cuánta Agilidad merece tu build. Es la misma característica que alimenta tu daño de Aire y tus golpes críticos en 1.29, así que la decisión rara vez se juega solo en el placaje.</p>

<h2>Qué cambia al leer una guía</h2>
<p>Cualquier consejo sobre comprar la salida de un placaje, o apilar pequeñas líneas de placaje en siete ranuras, viene de la rama moderna. No se traslada. Si un build te da una cifra de placaje que alcanzar, comprueba para qué versión se escribió antes de gastar una kama.</p>
<p>En tu build de aquí, las cifras de placaje y huida salen de tu Agilidad justamente por eso. Nuestra guía sobre <a href="/guides/ap-mp-range-caps/">puntos de acción, de movimiento y alcance</a> cubre las demás características que deciden un turno en Retro.</p>

<h2>Por qué las versiones difieren tanto</h2>
<p>1.29 quedó congelada antes de que la rama moderna convirtiera el placaje en dos características que el equipo puede dar. No llegó después la mecánica, llegó su etiqueta de precio. Es la misma razón por la que faltan aquí otras características que quizá busques. Nuestra guía sobre <a href="/guides/versions-explained/">las versiones</a> dice cuáles y por qué copiar un build de una versión a otra sale mal.</p>
<p><a href="/retro/setup/">Empieza un build de Retro</a> y la herramienta solo te ofrecerá lo que 1.29 tiene.</p>
''',
                },
                'pt': {
                    'title': 'No Dofus Retro o bloqueio vem da Agilidade',
                    'desc': 'Nenhum item do catálogo do 1.29 carrega uma linha de bloqueio ou de fuga. A mecânica existe assim mesmo: quem decide é a Agilidade, contra a do adversário.',
                    'lead': 'O Retro tem bloqueio, mas ninguém te vende. Não há linha para comprar num chapéu, só uma característica para subir.',
                    'body': '''
<h2>Nenhum equipamento carrega</h2>
<p>Percorremos toda a base do Dofus Retro atrás de bloqueio e de fuga, nos itens e nos bônus de conjunto, que vêm de duas fontes diferentes. A conta é <strong>zero em tudo</strong>. Nem um chapéu, nem um escudo, nem um dofus, em nível nenhum, e nenhum bônus de conjunto também.</p>
<p>Vale dizer com clareza: uma estatística que três itens carregam é rara, uma que nenhum carrega não se compra.</p>

<h2>Mas a mecânica existe, e quem manda é a Agilidade</h2>
<p>Não confunda catálogo vazio com mecânica ausente. No 1.29 você pode bloquear e ser bloqueado, e quem decide é a <strong>Agilidade</strong>, comparada com a do personagem à sua frente. É uma disputa entre duas características e não entre duas linhas de equipamento, e é por isso que nenhum item precisa carregar uma.</p>
<p>A consequência prática é o contrário do conselho moderno: no Retro você não caça peças de bloqueio, você decide quanta Agilidade o seu build merece. É a mesma característica que alimenta o seu dano de Ar e os seus golpes críticos no 1.29, então a decisão raramente é só sobre bloqueio.</p>

<h2>O que muda ao ler um guia</h2>
<p>Todo conselho sobre comprar a saída de um bloqueio, ou empilhar pequenas linhas de bloqueio em sete espaços, vem do ramo moderno. Não se transfere. Se um build te dá um número de bloqueio para alcançar, confira para que versão ele foi escrito antes de gastar uma kama.</p>
<p>No seu build aqui, os valores de bloqueio e fuga saem da sua Agilidade exatamente por isso. Nosso guia sobre <a href="/guides/ap-mp-range-caps/">pontos de ação, de movimento e alcance</a> cobre as outras estatísticas que decidem um turno no Retro.</p>

<h2>Por que as versões diferem tanto</h2>
<p>O 1.29 foi congelado antes de o ramo moderno transformar o bloqueio em duas estatísticas que o equipamento pode dar. Não foi a mecânica que chegou depois, foi a etiqueta de preço dela. É o mesmo motivo pelo qual faltam aqui outras estatísticas que você talvez procure. Nosso guia sobre <a href="/guides/versions-explained/">as versões</a> diz quais e por que copiar um build de uma versão para outra dá errado.</p>
<p><a href="/retro/setup/">Comece um build de Retro</a> e a ferramenta só vai oferecer o que o 1.29 tem.</p>
''',
                },
                'de': {
                    'title': 'In Dofus Retro kommt das Blocken aus der Flinkheit',
                    'desc': 'Kein Gegenstand im 1.29-Katalog trägt eine Blocken- oder Ausweichen-Zeile. Die Mechanik gibt es trotzdem: die Flinkheit entscheidet sie, gegen die des Gegners.',
                    'lead': 'Retro hat das Blocken, aber niemand verkauft es dir. Es gibt keine Zeile auf einem Hut zu kaufen, nur einen Wert zu steigern.',
                    'body': '''
<h2>Keine Ausrüstung trägt es</h2>
<p>Wir sind die ganze Dofus-Retro-Datenbank auf Blocken und Ausweichen durchgegangen, in den Gegenständen und in den Set-Boni, die aus zwei verschiedenen Quellen stammen. Das Ergebnis ist <strong>überall null</strong>. Kein Hut, kein Schild, kein Dofus, auf keiner Stufe, und auch kein Set-Bonus.</p>
<p>Das gehört klar gesagt: ein Wert auf drei Gegenständen ist selten, ein Wert auf keinem ist nichts, wonach man einkaufen kann.</p>

<h2>Die Mechanik gibt es aber, und die Flinkheit führt sie</h2>
<p>Verwechsle den leeren Katalog nicht mit einer fehlenden Mechanik. In 1.29 kannst du blocken und geblockt werden, und entschieden wird das von der <strong>Flinkheit</strong>, gegen die der Figur dir gegenüber. Es ist ein Vergleich zweier Werte und nicht zweier Ausrüstungszeilen, und genau deshalb muss kein Gegenstand eine tragen.</p>
<p>Die praktische Folge ist das Gegenteil des modernen Rats: auf Retro jagst du keine Blocken-Teile, du entscheidest, wie viel Flinkheit dein Build wert ist. Das ist derselbe Wert, der in 1.29 deinen Luftschaden und deine kritischen Treffer speist, also hängt die Entscheidung selten am Blocken allein.</p>

<h2>Was das beim Lesen eines Guides ändert</h2>
<p>Jeder Rat, sich aus einer Blockade freizukaufen oder kleine Blocken-Zeilen über sieben Plätze zu stapeln, stammt aus dem modernen Zweig. Er lässt sich nicht übertragen. Wenn ein Build dir eine Blocken-Zahl als Ziel nennt, prüfe vor dem ersten Kama, für welche Version er geschrieben wurde.</p>
<p>In deinem Build hier stammen die Blocken- und Ausweichen-Zahlen genau deshalb aus deiner Flinkheit. Unser Guide zu <a href="/guides/ap-mp-range-caps/">Aktionspunkten, Bewegungspunkten und Reichweite</a> behandelt die übrigen Werte, die eine Retro-Runde entscheiden.</p>

<h2>Warum die Versionen so weit auseinander liegen</h2>
<p>1.29 wurde eingefroren, bevor der moderne Zweig das Blocken in zwei Werte verwandelte, die Ausrüstung geben kann. Nicht die Mechanik kam später, sondern ihr Preisschild. Aus demselben Grund fehlen hier einige weitere Werte, die du vielleicht suchst. Unser Guide zu <a href="/guides/versions-explained/">den Versionen</a> nennt sie und erklärt, warum ein Build von einer Version zur anderen schiefgeht.</p>
<p><a href="/retro/setup/">Starte einen Retro-Build</a>, und das Werkzeug bietet dir nur an, was 1.29 hat.</p>
''',
                },
            },
        },
    },
    # ------------------------------------------------------------------ #
    # PvP resistance is on Retro gear, mostly shields
    'pvp-resistance': {
        'published': '2026-08-20',
        'version_groups': {'retro': 'retro'},
        'i18n_by_group': {
            'modern': {
                'en': {
                    'title': 'PvP resistance in modern Dofus: no item grants it',
                    'desc': 'In Dofus 3, the beta and Dofus 2, not one item gives PvP-specific resistance. What that means for your build, and the single exception on Dofus Touch.',
                    'lead': 'PvP resistance is a stat the game still knows about, but on the modern versions no piece of gear hands it to you. Here is what to do with that.',
                    'body': '''
<h2>Nothing in the catalogue gives it</h2>
<p>We checked every item in Dofus 3, in the beta and in Dofus 2: <strong>not a single one grants PvP-specific resistance</strong>. The stat exists in the game data, and the optimizer knows the ten lines it would occupy, but no hat, cloak, shield or ring anywhere in those versions puts a point into it.</p>
<p>So on the modern versions, the resistances you read on your build are the resistances you take, in a duel exactly as against a monster. There is no second set of numbers to chase.</p>

<h2>The one exception is on Dofus Touch</h2>
<p>Dofus Touch keeps <strong>two level 1 shields</strong> that still carry the old PvP lines. They are a leftover rather than a plan: nothing else in the version grants the stat, and at level 1 they matter to nobody building seriously.</p>

<h2>Do not copy Retro advice here</h2>
<p>Dofus Retro is a different story, and PvP guides written for it circulate widely. There, [[pieces:pvp:retro]] items grant PvP resistance and the stat is worth planning around at low level. None of that transfers. If you are reading a PvP guide, check which version it was written for before you buy anything.</p>
<p>On the modern versions, build your resistances the ordinary way and read our guide on resistance to see how the percentage and the flat lines stack.</p>
''',
                },
                'fr': {
                    'title': 'La résistance PvP dans le Dofus moderne : aucun objet n’en donne',
                    'desc': "Sur Dofus 3, la bêta et Dofus 2, aucun objet ne donne de résistance spécifique au PvP. Ce que ça change pour ton build, et la seule exception sur Dofus Touch.",
                    'lead': "La résistance PvP est une stat que le jeu connaît encore, mais sur les versions modernes aucun équipement ne t’en donne. Voici quoi en faire.",
                    'body': '''
<h2>Rien dans le catalogue n’en donne</h2>
<p>Nous avons vérifié chaque objet de Dofus 3, de la bêta et de Dofus 2 : <strong>pas un seul ne donne de résistance spécifique au PvP</strong>. La stat existe bien dans les données du jeu, et l’optimiseur connaît les dix lignes qu’elle occuperait, mais aucun chapeau, cape, bouclier ou anneau de ces versions n’y met le moindre point.</p>
<p>Sur les versions modernes, les résistances affichées sur ton build sont donc celles que tu encaisses, en duel comme face à un monstre. Il n’y a pas un second jeu de chiffres à courir après.</p>

<h2>La seule exception est sur Dofus Touch</h2>
<p>Dofus Touch conserve <strong>deux boucliers de niveau 1</strong> qui portent encore les anciennes lignes PvP. C’est un reliquat plus qu’un choix : rien d’autre dans la version ne donne cette stat, et au niveau 1 ils ne pèsent sur aucun build sérieux.</p>

<h2>Ne recopie pas les conseils Retro ici</h2>
<p>Dofus Retro est une autre histoire, et les guides PvP écrits pour lui circulent beaucoup. Là-bas, [[pieces:pvp:retro]] objets donnent de la résistance PvP et la stat mérite qu’on la planifie à bas niveau. Rien de tout ça ne se transpose. Quand tu lis un guide PvP, vérifie pour quelle version il a été écrit avant d’acheter quoi que ce soit.</p>
<p>Sur les versions modernes, monte tes résistances normalement, et lis notre guide sur la résistance pour voir comment les lignes en pourcentage et les lignes fixes s’additionnent.</p>
''',
                },
                'es': {
                    'title': 'La resistencia PvP en el Dofus moderno: ningún objeto la da',
                    'desc': 'En Dofus 3, la beta y Dofus 2 no hay ni un objeto que dé resistencia específica al PvP. Qué significa para tu build, y la única excepción en Dofus Touch.',
                    'lead': 'La resistencia PvP es una característica que el juego sigue conociendo, pero en las versiones modernas ningún equipo te la da. Esto es lo que conviene hacer.',
                    'body': '''
<h2>Nada en el catálogo la da</h2>
<p>Hemos revisado todos los objetos de Dofus 3, de la beta y de Dofus 2: <strong>ni uno solo da resistencia específica al PvP</strong>. La característica existe en los datos del juego, y el optimizador conoce las diez líneas que ocuparía, pero ningún sombrero, capa, escudo o anillo de esas versiones le pone un punto.</p>
<p>En las versiones modernas, las resistencias que ves en tu build son las que recibes, tanto en duelo como contra un monstruo. No hay un segundo conjunto de números que perseguir.</p>

<h2>La única excepción está en Dofus Touch</h2>
<p>Dofus Touch conserva <strong>dos escudos de nivel 1</strong> que todavía llevan las viejas líneas de PvP. Son un resto, no un plan: nada más en la versión da la característica, y a nivel 1 no le importan a nadie que construya en serio.</p>

<h2>No copies aquí los consejos de Retro</h2>
<p>Dofus Retro es otra historia, y las guías de PvP escritas para él circulan mucho. Allí [[pieces:pvp:retro]] objetos dan resistencia PvP y la característica merece planificarse a nivel bajo. Nada de eso se traslada. Si lees una guía de PvP, comprueba para qué versión se escribió antes de comprar nada.</p>
<p>En las versiones modernas sube tus resistencias de la forma habitual y lee nuestra guía sobre la resistencia para ver cómo se suman las líneas en porcentaje y las fijas.</p>
''',
                },
                'pt': {
                    'title': 'A resistência PvP no Dofus moderno: nenhum item a dá',
                    'desc': 'No Dofus 3, no beta e no Dofus 2 não há um único item que dê resistência específica ao PvP. O que isso muda no seu build, e a única exceção no Dofus Touch.',
                    'lead': 'A resistência PvP é um atributo que o jogo ainda conhece, mas nas versões modernas nenhum equipamento a dá para você. Veja o que fazer com isso.',
                    'body': '''
<h2>Nada no catálogo a dá</h2>
<p>Verificamos todos os itens do Dofus 3, do beta e do Dofus 2: <strong>nenhum dá resistência específica ao PvP</strong>. O atributo existe nos dados do jogo, e o otimizador conhece as dez linhas que ele ocuparia, mas nenhum chapéu, capa, escudo ou anel dessas versões coloca um ponto nele.</p>
<p>Nas versões modernas, as resistências que você vê no seu build são as que valem, tanto em duelo como contra um monstro. Não há um segundo conjunto de números para perseguir.</p>

<h2>A única exceção está no Dofus Touch</h2>
<p>O Dofus Touch mantém <strong>dois escudos de nível 1</strong> que ainda carregam as antigas linhas de PvP. São um resto, não um plano: nada mais na versão dá esse atributo, e no nível 1 eles não pesam em nenhum build sério.</p>

<h2>Não copie aqui os conselhos do Retro</h2>
<p>O Dofus Retro é outra história, e os guias de PvP escritos para ele circulam muito. Lá, [[pieces:pvp:retro]] itens dão resistência PvP e o atributo merece ser planejado em nível baixo. Nada disso se transfere. Se você está lendo um guia de PvP, confira para que versão ele foi escrito antes de comprar qualquer coisa.</p>
<p>Nas versões modernas, suba suas resistências da forma normal e leia o nosso guia sobre a resistência para ver como se somam as linhas em porcentagem e as fixas.</p>
''',
                },
                'de': {
                    'title': 'PvP-Resistenz im modernen Dofus: kein Gegenstand gibt sie',
                    'desc': 'In Dofus 3, der Beta und Dofus 2 gibt kein Gegenstand PvP-Resistenz. Was das für deinen Build bedeutet, und die Ausnahme in Dofus Touch.',
                    'lead': 'PvP-Resistenz ist ein Wert, den das Spiel weiterhin kennt, aber in den modernen Versionen gibt ihn dir keine Ausrüstung. Das solltest du damit anfangen.',
                    'body': '''
<h2>Nichts im Katalog gibt sie</h2>
<p>Wir haben jeden Gegenstand in Dofus 3, in der Beta und in Dofus 2 geprüft: <strong>kein einziger gibt PvP-spezifische Resistenz</strong>. Der Wert steht in den Spieldaten, und das Tool kennt die zehn Zeilen, die er belegen würde, aber kein Hut, Umhang, Schild oder Ring dieser Versionen setzt einen Punkt hinein.</p>
<p>In den modernen Versionen sind die Resistenzen auf deinem Build also genau die, die du abbekommst, im Duell wie gegen ein Monster. Es gibt keinen zweiten Satz Zahlen, hinter dem du herlaufen musst.</p>

<h2>Die einzige Ausnahme steht in Dofus Touch</h2>
<p>Dofus Touch behält <strong>zwei Schilde auf Stufe 1</strong>, die noch die alten PvP-Zeilen tragen. Das ist ein Überbleibsel und kein Plan: nichts anderes in der Version gibt den Wert, und auf Stufe 1 spielen sie für keinen ernsthaften Build eine Rolle.</p>

<h2>Übernimm hier keine Retro-Ratschläge</h2>
<p>Dofus Retro ist eine andere Geschichte, und dafür geschriebene PvP-Guides kursieren viel. Dort geben [[pieces:pvp:retro]] Gegenstände PvP-Resistenz, und auf niedriger Stufe lohnt es sich, den Wert einzuplanen. Nichts davon lässt sich übertragen. Wenn du einen PvP-Guide liest, prüfe zuerst, für welche Version er geschrieben wurde.</p>
<p>Baue in den modernen Versionen deine Resistenzen ganz normal auf und lies unseren Guide zur Resistenz, um zu sehen, wie sich prozentuale und feste Zeilen addieren.</p>
''',
                },
            },
            'retro': {
                'en': {
                    'title': 'PvP resistance in Dofus Retro: a shield stat, and only to level 50',
                    'desc': 'Only Dofus Retro makes PvP resistance worth a slot. Of the [[pieces:pvp]] items that give it, [[pieces:pvp:Shield]] are shields, none above level 50.',
                    'lead': 'PvP resistance is its own stat, separate from the resistance you already carry. In Dofus Retro a small, very lopsided set of items grants it, and the shape of that set decides how you can use it.',
                    'body': '''
<h2>It is a stat of its own</h2>
<p>PvP resistance does not replace your ordinary resistance and does not show up in the same line. It sits beside it, and it only counts against other players. That is why a build can look identical in the resistance rows and still behave differently in a duel.</p>
<p>Because it is separate, it is easy to forget: your build page adds it up quietly, and unless you go looking you never see how much of it your gear carries.</p>

<h2>Almost all of it is on shields</h2>
<p>We went through the whole Retro item database. <strong>[[pieces:pvp]] items grant PvP resistance, and [[pieces:pvp:Shield]] of them are shields.</strong> The other two are one cloak and one ring. No hat, no amulet, no belt, no boots, no weapon anywhere in the version gives a single point.</p>
<p>That changes how you plan. PvP resistance is not something you spread across a build the way you spread fire resistance: it is one slot, and the choice is which shield you carry.</p>

<h2>Nothing above level 50</h2>
<p>Every one of those [[pieces:pvp]] items sits between level 1 and level 50, and the largest single line we found is 55. Past level 50 the stat simply stops being handed out, so a high level character cannot build for it at all.</p>
<p>In practice that makes PvP resistance a low level concern. If you fight in the early brackets it is worth a shield slot; if you are levelling past it, the stat quietly leaves your build and never comes back.</p>

<h2>Seeing it on your own build</h2>
<p>Our comparison page can fold PvP resistance into the resistance rows when the builds you are comparing actually carry some, so you can see what a PvP shield really buys you against a plain one. The option only appears when at least one of the compared builds has the stat, which on Retro means one of them is wearing one of those [[pieces:pvp]] items.</p>
''',
                },
                'fr': {
                    'title': 'La résistance PvP en Dofus Retro : une stat de bouclier, et seulement jusqu’au niveau 50',
                    'desc': 'Seul Dofus Retro rend la résistance PvP utile : sur [[pieces:pvp]] objets, [[pieces:pvp:Shield]] sont des boucliers, et aucun ne dépasse le niveau 50.',
                    'lead': "La résistance PvP est une stat à part, distincte de la résistance que tu portes déjà. En Dofus Retro, un petit ensemble d’objets très déséquilibré en donne, et la forme de cet ensemble décide de ce que tu peux en faire.",
                    'body': '''
<h2>C’est une stat à part entière</h2>
<p>La résistance PvP ne remplace pas ta résistance ordinaire et n’apparaît pas sur la même ligne. Elle se place à côté, et elle ne compte que face aux autres joueurs. C’est pour ça que deux builds peuvent afficher les mêmes lignes de résistance et se comporter différemment en duel.</p>
<p>Comme elle est séparée, on l’oublie facilement : ta page de build l’additionne discrètement, et sans aller la chercher tu ne vois jamais combien ton équipement en porte.</p>

<h2>Presque tout est sur les boucliers</h2>
<p>Nous avons parcouru toute la base d’objets Retro. <strong>[[pieces:pvp]] objets donnent de la résistance PvP, et [[pieces:pvp:Shield]] sont des boucliers.</strong> Les deux autres sont une cape et un anneau. Aucun chapeau, aucune amulette, aucune ceinture, aucune botte, aucune arme de la version n’en donne le moindre point.</p>
<p>Ça change la façon de planifier. La résistance PvP ne se répartit pas sur un build comme la résistance feu : c’est un seul emplacement, et toute la question est de savoir quel bouclier tu portes.</p>

<h2>Rien au-dessus du niveau 50</h2>
<p>Ces [[pieces:pvp]] objets se situent tous entre le niveau 1 et le niveau 50, et la plus grosse ligne que nous ayons trouvée vaut 55. Passé le niveau 50, la stat cesse simplement d’être distribuée, donc un personnage haut niveau ne peut pas construire autour d’elle.</p>
<p>En pratique, c’est donc une affaire de bas niveau. Si tu te bats dans les premières tranches, elle mérite un emplacement de bouclier ; si tu montes au-delà, la stat quitte discrètement ton build et n’y revient jamais.</p>

<h2>La voir sur ton propre build</h2>
<p>Notre page de comparaison peut intégrer la résistance PvP dans les lignes de résistance quand les builds comparés en portent vraiment, pour que tu voies ce qu’un bouclier PvP t’apporte face à un bouclier ordinaire. L’option n’apparaît que si au moins un des builds comparés a la stat, ce qui en Retro veut dire qu’il porte un de ces [[pieces:pvp]] objets.</p>
''',
                },
                'es': {
                    'title': 'La resistencia PvP en Dofus Retro: una característica de escudo, y solo hasta nivel 50',
                    'desc': 'Solo en Dofus Retro sirve la resistencia PvP. De los [[pieces:pvp]] objetos que la dan, [[pieces:pvp:Shield]] son escudos, y ninguno pasa del nivel 50.',
                    'lead': 'La resistencia PvP es una característica aparte, distinta de la resistencia que ya llevas. En Dofus Retro la da un conjunto de objetos pequeño y muy desequilibrado, y la forma de ese conjunto decide cómo puedes usarla.',
                    'body': '''
<h2>Es una característica propia</h2>
<p>La resistencia PvP no sustituye a tu resistencia normal y no aparece en la misma línea. Va al lado, y solo cuenta frente a otros jugadores. Por eso dos builds pueden mostrar las mismas líneas de resistencia y comportarse distinto en un duelo.</p>
<p>Al estar separada se olvida con facilidad: tu página de build la suma en silencio y, si no la buscas, nunca ves cuánta lleva tu equipo.</p>

<h2>Casi todo está en los escudos</h2>
<p>Recorrimos toda la base de objetos de Retro. <strong>[[pieces:pvp]] objetos dan resistencia PvP, y [[pieces:pvp:Shield]] son escudos.</strong> Los otros dos son una capa y un anillo. Ningún sombrero, amuleto, cinturón, bota ni arma de la versión da un solo punto.</p>
<p>Eso cambia la planificación. La resistencia PvP no se reparte por el build como la resistencia de fuego: es una sola ranura, y toda la cuestión es qué escudo llevas.</p>

<h2>Nada por encima del nivel 50</h2>
<p>Esos [[pieces:pvp]] objetos están todos entre el nivel 1 y el 50, y la línea más alta que encontramos vale 55. Pasado el nivel 50 la característica deja de repartirse, así que un personaje de nivel alto no puede construir alrededor de ella.</p>
<p>En la práctica es un asunto de nivel bajo. Si peleas en los primeros tramos merece una ranura de escudo; si sigues subiendo, la característica abandona tu build sin ruido y no vuelve.</p>

<h2>Verla en tu propio build</h2>
<p>Nuestra página de comparación puede sumar la resistencia PvP a las líneas de resistencia cuando los builds comparados la llevan de verdad, para que veas qué te aporta un escudo PvP frente a uno normal. La opción solo aparece si al menos uno de los builds comparados tiene la característica, lo que en Retro significa que lleva uno de esos [[pieces:pvp]] objetos.</p>
''',
                },
                'pt': {
                    'title': 'A resistência PvP no Dofus Retro: um atributo de escudo, e só até o nível 50',
                    'desc': 'Só no Dofus Retro a resistência PvP vale um espaço. Dos [[pieces:pvp]] itens que a dão, [[pieces:pvp:Shield]] são escudos, e nenhum passa do nível 50.',
                    'lead': 'A resistência PvP é um atributo à parte, distinto da resistência que você já tem. No Dofus Retro ela vem de um grupo de itens pequeno e muito desequilibrado, e a forma desse grupo decide o que você pode fazer com ela.',
                    'body': '''
<h2>É um atributo por si só</h2>
<p>A resistência PvP não substitui a sua resistência normal e não aparece na mesma linha. Fica ao lado, e só conta contra outros jogadores. É por isso que dois builds podem mostrar as mesmas linhas de resistência e se comportar de forma diferente num duelo.</p>
<p>Por estar separada, é fácil esquecê-la: a página do seu build a soma em silêncio e, se você não procurar, nunca vê quanta o seu equipamento carrega.</p>

<h2>Quase tudo está nos escudos</h2>
<p>Percorremos toda a base de itens do Retro. <strong>[[pieces:pvp]] itens dão resistência PvP, e [[pieces:pvp:Shield]] são escudos.</strong> Os outros dois são uma capa e um anel. Nenhum chapéu, amuleto, cinto, bota ou arma da versão dá um único ponto.</p>
<p>Isso muda o planejamento. A resistência PvP não se espalha pelo build como a resistência de fogo: é um único espaço, e toda a questão é saber que escudo você usa.</p>

<h2>Nada acima do nível 50</h2>
<p>Esses [[pieces:pvp]] itens estão todos entre o nível 1 e o 50, e a maior linha que encontramos vale 55. Passado o nível 50 o atributo simplesmente deixa de ser distribuído, então um personagem de nível alto não consegue montar um build em volta dele.</p>
<p>Na prática é um assunto de nível baixo. Se você luta nas primeiras faixas, vale um espaço de escudo; se continua subindo, o atributo sai do seu build sem barulho e não volta.</p>

<h2>Vê-la no seu próprio build</h2>
<p>A nossa página de comparação pode somar a resistência PvP às linhas de resistência quando os builds comparados realmente a têm, para você ver o que um escudo PvP dá em relação a um normal. A opção só aparece se pelo menos um dos builds comparados tiver o atributo, o que no Retro significa que ele usa um daqueles [[pieces:pvp]] itens.</p>
''',
                },
                'de': {
                    'title': 'PvP-Resistenz in Dofus Retro: ein Schildwert, und nur bis Stufe 50',
                    'desc': 'Nur in Dofus Retro lohnt sich PvP-Resistenz für einen Platz: von [[pieces:pvp]] Gegenständen sind [[pieces:pvp:Shield]] Schilde, keiner über Stufe 50.',
                    'lead': 'PvP-Resistenz ist ein eigener Wert, getrennt von der Resistenz, die du ohnehin trägst. In Dofus Retro gibt ihn eine kleine, sehr einseitige Gruppe von Gegenständen, und deren Zuschnitt entscheidet, was du damit anfangen kannst.',
                    'body': '''
<h2>Ein Wert für sich</h2>
<p>PvP-Resistenz ersetzt deine gewöhnliche Resistenz nicht und steht nicht in derselben Zeile. Sie steht daneben und zählt nur gegen andere Spieler. Deshalb können zwei Builds in den Resistenzzeilen gleich aussehen und sich im Duell trotzdem unterschiedlich verhalten.</p>
<p>Weil sie getrennt geführt wird, vergisst man sie leicht: deine Build-Seite zählt sie still zusammen, und wenn du nicht danach suchst, siehst du nie, wie viel davon deine Ausrüstung trägt.</p>

<h2>Fast alles steckt in Schilden</h2>
<p>Wir sind die gesamte Retro-Gegenstandsdatenbank durchgegangen. <strong>[[pieces:pvp]] Gegenstände geben PvP-Resistenz, und [[pieces:pvp:Shield]] davon sind Schilde.</strong> Die anderen beiden sind ein Umhang und ein Ring. Kein Hut, kein Amulett, kein Gürtel, keine Stiefel und keine Waffe der Version geben einen einzigen Punkt.</p>
<p>Das ändert die Planung. PvP-Resistenz verteilt sich nicht über den Build wie Feuerresistenz: es ist ein einziger Platz, und die ganze Frage lautet, welchen Schild du trägst.</p>

<h2>Nichts über Stufe 50</h2>
<p>Alle [[pieces:pvp]] Gegenstände liegen zwischen Stufe 1 und Stufe 50, und die größte Einzelzeile, die wir gefunden haben, beträgt 55. Über Stufe 50 wird der Wert schlicht nicht mehr vergeben, ein Charakter auf hoher Stufe kann also gar nicht darauf bauen.</p>
<p>In den niedrigen Stufenbereichen kann sich dafür ein Schildplatz lohnen. Auf höheren Stufen spielt der Wert für deinen Build keine Rolle mehr.</p>

<h2>Sie im eigenen Build sehen</h2>
<p>Unsere Vergleichsseite kann PvP-Resistenz in die Resistenzzeilen einrechnen, wenn die verglichenen Builds tatsächlich welche tragen, damit du siehst, was ein PvP-Schild gegenüber einem gewöhnlichen wirklich bringt. Die Option erscheint nur, wenn mindestens einer der verglichenen Builds den Wert hat, in Retro also einen dieser [[pieces:pvp]] Gegenstände trägt.</p>
''',
                },
            },
        },
    },
    'critical-hits': {
        'published': '2026-07-22',
        'version_groups': {'retro': 'retro'},
        'i18n_by_group': {
            'modern': {
                'en': {
                    'title': 'Critical hits in modern Dofus: how they really work',
                    'desc': "In modern Dofus, crit is a percentage: spell base plus gear, all the way to 100%, and Agility does nothing. How to build for critical hits.",
                    'lead': "In Dofus 3, the beta, Dofus 2 and Touch, critical hits run on percentages. Here is what actually drives your crit rate, and when to build for it.",
                    'body': '''
<h2>How critical hits work now</h2>
<p>In modern Dofus (Dofus 3, the beta, Dofus 2 and Touch), your critical hit rate is a <strong>percentage</strong>. Every spell and weapon has its own base crit chance, usually somewhere between 5% and 25%. Gear that gives +Critical Hits adds its percentage on top of that base, and the total is your chance to crit with that attack.</p>

<h2>Agility does not touch your crit rate</h2>
<p>This is the big difference from the old game: in modern Dofus, <strong>Agility has no effect on critical hits</strong>. Your crit rate comes only from the spell's base and your gear's +Critical Hits. Building Agility for crits is a Retro habit that does nothing here.</p>

<h2>How high it goes, and crit damage</h2>
<p>There is no 50% ceiling any more. Since the crit overhaul, update 2.29 on Dofus and the same rework on Touch, the two numbers simply add up, and <strong>100% is reachable</strong> if the spell's base plus your gear gets you there: every hit crits. The other end has a floor instead, <strong>1%</strong>, so an attack that can crit at all never drops below one chance in a hundred, however much critical resistance is thrown at you. Separately, the Critical Damage stat (the "+X on critical hits" you see on items) makes your crits hit harder but does <em>not</em> change how often they land. Chance and damage are two different stats.</p>

<h2>When to build for crits</h2>
<p>Crits are worth chasing when the spell's critical line adds a meaningful bonus and you can push the rate high enough to rely on it. A spell that gains little on a crit, or a build stuck at a low rate, is usually better served by flat damage or Power. In the Fashionista, weight Critical Hits when your key spells reward it, and check the spell before you commit.</p>

<p><em>Wondering if crits fit your build? <a href="/setup/">Weight them here.</a></em></p>
''',
                },
                'fr': {
                    'title': "Les coups critiques sur le Dofus moderne : comment ça marche",
                    'desc': "Sur le Dofus moderne, le critique est un pourcentage : base du sort plus stuff, jusqu'à 100 %, et l'Agilité n'y fait rien. Comment build pour les critiques.",
                    'lead': "Sur Dofus 3, la bêta, Dofus 2 et Touch, les coups critiques tournent en pourcentages. Voici ce qui décide vraiment ton taux, et quand build pour.",
                    'body': '''
<h2>Comment marchent les coups critiques aujourd'hui</h2>
<p>Sur le Dofus moderne (Dofus 3, la bêta, Dofus 2 et Touch), ton taux de coup critique est un <strong>pourcentage</strong>. Chaque sort et chaque arme a sa propre chance de critique de base, en général entre 5 % et 25 %. Le stuff qui donne des +Coups Critiques ajoute son pourcentage par-dessus cette base, et le total est ta chance de critiquer avec cette attaque.</p>

<h2>L'Agilité ne touche pas ton taux de critique</h2>
<p>C'est la grande différence avec l'ancien jeu : sur le Dofus moderne, <strong>l'Agilité n'a aucun effet sur les coups critiques</strong>. Ton taux vient uniquement de la base du sort et des +Coups Critiques de ton stuff. Monter l'Agilité pour les critiques est un réflexe Retro qui ne sert à rien ici.</p>

<h2>Jusqu'où ça monte, et les dommages critiques</h2>
<p>Il n'y a plus de plafond à 50 %. Depuis la refonte des critiques, la mise à jour 2.29 sur Dofus et la même refonte sur Touch, les deux nombres s'additionnent simplement, et <strong>les 100 % sont atteignables</strong> si la base du sort plus ton stuff t'y emmènent : chaque coup passe en critique. De l'autre côté il y a un plancher, <strong>1 %</strong> : une attaque qui peut critiquer ne descend jamais sous une chance sur cent, peu importe la résistance aux critiques qu'on t'envoie. À part ça, la stat Dommages Critiques (le «&nbsp;+X en cas de critique&nbsp;» sur les items) fait taper tes critiques plus fort mais ne change <em>pas</em> leur fréquence. Chance et dégâts sont deux stats différentes.</p>

<h2>Quand build pour les critiques</h2>
<p>Les critiques valent le coup quand la ligne critique du sort ajoute un vrai bonus et que tu peux monter le taux assez haut pour compter dessus. Un sort qui gagne peu en critique, ou un build coincé à un taux bas, est souvent mieux servi par des dommages fixes ou de la Puissance. Dans Dofus Fashionista, pondère les Coups Critiques quand tes sorts clés le récompensent, et vérifie le sort avant de t'engager.</p>

<p><em>Tu te demandes si les critiques collent à ton build ? <a href="/setup/">Pondère-les ici.</a></em></p>
''',
                },
                'es': {
                    'title': "Los golpes críticos en el Dofus moderno: cómo funcionan",
                    'desc': "En el Dofus moderno, el crítico es un porcentaje: base del hechizo más equipo, hasta el 100 %, y la Agilidad no hace nada. Cómo construir para críticos.",
                    'lead': "En Dofus 3, la beta, Dofus 2 y Touch, los golpes críticos van por porcentajes. Esto es lo que decide de verdad tu tasa, y cuándo construir para ella.",
                    'body': '''
<h2>Cómo funcionan los críticos ahora</h2>
<p>En el Dofus moderno (Dofus 3, la beta, Dofus 2 y Touch), tu tasa de golpe crítico es un <strong>porcentaje</strong>. Cada hechizo y cada arma tiene su propia probabilidad de crítico base, normalmente entre el 5 % y el 25 %. El equipo que da +Golpes Críticos suma su porcentaje sobre esa base, y el total es tu probabilidad de criticar con ese ataque.</p>

<h2>La Agilidad no toca tu tasa de crítico</h2>
<p>Esta es la gran diferencia con el juego antiguo: en el Dofus moderno, <strong>la Agilidad no tiene ningún efecto sobre los golpes críticos</strong>. Tu tasa viene solo de la base del hechizo y de los +Golpes Críticos de tu equipo. Subir Agilidad para los críticos es un hábito de Retro que aquí no sirve de nada.</p>

<h2>Hasta dónde llega, y el daño crítico</h2>
<p>Ya no hay techo del 50 %. Desde la remodelación de los críticos, la actualización 2.29 en Dofus y la misma revisión en Touch, los dos números simplemente se suman, y <strong>se puede llegar al 100 %</strong> si la base del hechizo más tu equipo te llevan ahí: todos los golpes son críticos. En el otro extremo hay un suelo, el <strong>1 %</strong>: un ataque que puede criticar nunca baja de una probabilidad entre cien, por mucha resistencia a críticos que te echen encima. Aparte, la característica Daño Crítico (el «+X en crítico» de los objetos) hace que tus críticos peguen más fuerte pero <em>no</em> cambia su frecuencia. Probabilidad y daño son dos características distintas.</p>

<h2>Cuándo construir para críticos</h2>
<p>Los críticos merecen la pena cuando la línea crítica del hechizo añade un bonus real y puedes subir la tasa lo suficiente como para depender de ella. Un hechizo que gana poco en crítico, o un build atascado en una tasa baja, suele estar mejor servido con daño fijo o Potencia. En Dofus Fashionista, pondera los Golpes Críticos cuando tus hechizos clave lo recompensen, y revisa el hechizo antes de comprometerte.</p>

<p><em>¿Te preguntas si los críticos encajan en tu build? <a href="/setup/">Pondéralos aquí.</a></em></p>
''',
                },
                'pt': {
                    'title': "Os golpes críticos no Dofus moderno: como funcionam",
                    'desc': "No Dofus moderno, o crítico é uma porcentagem: base do feitiço mais equipamento, até 100 %, e a Agilidade não faz nada. Como construir para críticos.",
                    'lead': "No Dofus 3, no beta, no Dofus 2 e no Touch, os golpes críticos funcionam por porcentagens. Aqui está o que decide sua taxa, e quando construir para ela.",
                    'body': '''
<h2>Como os críticos funcionam agora</h2>
<p>No Dofus moderno (Dofus 3, o beta, Dofus 2 e Touch), sua taxa de golpe crítico é uma <strong>porcentagem</strong>. Cada feitiço e cada arma tem sua própria chance de crítico base, geralmente entre 5 % e 25 %. O equipamento que dá +Golpes Críticos soma sua porcentagem sobre essa base, e o total é sua chance de critar com aquele ataque.</p>

<h2>A Agilidade não mexe na sua taxa de crítico</h2>
<p>Essa é a grande diferença em relação ao jogo antigo: no Dofus moderno, <strong>a Agilidade não tem nenhum efeito sobre os golpes críticos</strong>. Sua taxa vem só da base do feitiço e dos +Golpes Críticos do seu equipamento. Subir Agilidade para os críticos é um hábito de Retro que aqui não serve para nada.</p>

<h2>Até onde vai, e os danos críticos</h2>
<p>Não existe mais teto de 50 %. Desde a reformulação dos críticos, a atualização 2.29 no Dofus e a mesma revisão no Touch, os dois números simplesmente se somam, e <strong>dá para chegar a 100 %</strong> se a base do feitiço mais o seu equipamento te levarem lá: todo golpe sai crítico. Do outro lado existe um piso, <strong>1 %</strong>: um ataque que pode critar nunca cai abaixo de uma chance em cem, por mais resistência a críticos que joguem em você. À parte disso, o atributo Danos Críticos (o “+X no crítico” dos itens) faz seus críticos baterem mais forte mas <em>não</em> muda a frequência deles. Chance e dano são dois atributos diferentes.</p>

<h2>Quando construir para críticos</h2>
<p>Os críticos valem a pena quando a linha crítica do feitiço adiciona um bônus real e você consegue subir a taxa alto o bastante para contar com ela. Um feitiço que ganha pouco no crítico, ou um build preso numa taxa baixa, costuma ser melhor servido por dano fixo ou Potência. No Fashionista, pondere os Golpes Críticos quando seus feitiços principais recompensarem, e confira o feitiço antes de se comprometer.</p>

<p><em>Será que os críticos combinam com seu build? <a href="/setup/">Pondere-os aqui.</a></em></p>
''',
                },
                'de': {
                    'title': "Kritische Treffer im modernen Dofus: wie sie wirklich funktionieren",
                    'desc': "Im modernen Dofus ist Kritisch ein Prozentwert: Zauber-Basis plus Ausrüstung, bis zu 100 %, und Flinkheit bringt nichts. So baust du auf Kritische.",
                    'lead': "In Dofus 3, der Beta, Dofus 2 und Touch laufen kritische Treffer über Prozente. Hier steht, was deine Kritrate wirklich treibt, und wann du darauf baust.",
                    'body': '''
<h2>Wie kritische Treffer heute funktionieren</h2>
<p>Im modernen Dofus (Dofus 3, die Beta, Dofus 2 und Touch) ist deine kritische Trefferrate ein <strong>Prozentwert</strong>. Jeder Zauber und jede Waffe hat eine eigene Basis-Kritchance, meist zwischen 5 % und 25 %. Ausrüstung mit +Kritische Treffer addiert ihren Prozentsatz auf diese Basis, und die Summe ist deine Chance, mit diesem Angriff kritisch zu treffen.</p>

<h2>Flinkheit berührt deine Kritrate nicht</h2>
<p>Das ist der große Unterschied zum alten Spiel: im modernen Dofus hat <strong>Flinkheit keinerlei Wirkung auf kritische Treffer</strong>. Deine Rate kommt allein aus der Zauber-Basis und den +Kritische Treffer deiner Ausrüstung. Flinkheit für Kritische zu steigern ist eine Retro-Gewohnheit, die hier nichts bringt.</p>

<h2>Wie hoch es geht, und der kritische Schaden</h2>
<p>Eine 50-%-Grenze gibt es nicht mehr. Seit der Überarbeitung der Kritischen, Update 2.29 bei Dofus und dieselbe Umstellung bei Touch, addieren sich die beiden Zahlen einfach, und <strong>100 % sind erreichbar</strong>, wenn Zauber-Basis plus Ausrüstung dich dorthin bringen: dann sitzt jeder Treffer kritisch. Am anderen Ende steht stattdessen eine Untergrenze von <strong>1 %</strong>: ein Angriff, der überhaupt kritisch treffen kann, fällt nie unter eine Chance von eins zu hundert, wie viel kritische Resistenz dir auch entgegengesetzt wird. Davon getrennt lässt der Wert Kritischer Schaden (das „+X bei kritischem Treffer“ auf Items) deine Kritischen härter treffen, ändert aber <em>nicht</em>, wie oft sie landen. Chance und Schaden sind zwei verschiedene Werte.</p>

<h2>Wann du auf Kritische baust</h2>
<p>Kritische lohnen sich, wenn die kritische Zeile des Zaubers einen echten Bonus gibt und du die Rate hoch genug bringst, um dich darauf zu verlassen. Ein Zauber, der beim Kritischen kaum gewinnt, oder ein Build mit niedriger Rate, fährt oft besser mit festem Schaden oder Schlagkraft. Gewichte im Fashionista Kritische Treffer, wenn deine Schlüsselzauber es belohnen, und prüfe den Zauber, bevor du dich festlegst.</p>

<p><em>Fragst du dich, ob Kritische zu deinem Build passen? <a href="/setup/">Gewichte sie hier.</a></em></p>
''',
                },
            },
            'retro': {
                'en': {
                    'title': 'Critical hits in Dofus Retro: the 1/X system',
                    'desc': "Dofus Retro (1.29) uses the old crit system: a 1/X fraction, capped at 1/2, and Agility raises your rate. How to build for critical hits.",
                    'lead': "Dofus Retro (1.29) keeps the classic crit system, and it works nothing like modern Dofus. Here is how your critical hit rate really works.",
                    'body': '''
<h2>How critical hits work in Retro</h2>
<p>Dofus Retro (1.29) uses the old system: your critical hit rate is a <strong>fraction, written 1/X</strong>. A weapon or spell listed at 1/30 crits once in thirty hits on average. The lower the X, the more often you crit, and gear and characteristics can push it down.</p>

<h2>Agility is your crit stat</h2>
<p>Here is the key Retro difference: <strong>Agility raises your critical hit rate</strong>. Investing in Agility lowers your crit fraction, so an Agility build crits noticeably more often. This is the opposite of modern Dofus, where Agility does nothing for crits. On Retro, if you want reliable crits, Agility is part of the plan alongside +Critical Hits gear.</p>

<h2>The cap, and crit damage</h2>
<p>Your crit rate cannot go better than <strong>1/2</strong> (a one-in-two chance), no matter how much Agility and gear you stack. Past that, more crit rate is wasted. The critical-damage bonus on gear makes your crits hit harder but does <em>not</em> change how often they land.</p>

<h2>When to build for crits</h2>
<p>On Retro, crits pay off when the extra critical damage is worth the Agility and gear you spend to reach a good rate. Some builds lean fully into Agility for both dodge and crits; others take crits as a bonus on top of a Strength or Chance build. In the Fashionista, weight Critical Hits (and Agility) when your weapon and spells reward the crit, and leave them low when they do not.</p>

<p><em>Building for Retro crits? <a href="/setup/">Set your weights here.</a></em></p>
''',
                },
                'fr': {
                    'title': "Les coups critiques sur Dofus Retro : le système en 1/X",
                    'desc': "Dofus Retro (1.29) garde l'ancien système : une fraction 1/X, plafonnée à 1/2, et l'Agilité monte ton taux. Comment build pour les coups critiques.",
                    'lead': "Dofus Retro (1.29) garde le système de critique classique, et il ne marche pas du tout comme le Dofus moderne. Voici comment ton taux fonctionne vraiment.",
                    'body': '''
<h2>Comment marchent les critiques sur Retro</h2>
<p>Dofus Retro (1.29) utilise l'ancien système : ton taux de coup critique est une <strong>fraction, notée 1/X</strong>. Une arme ou un sort à 1/30 critique une fois sur trente en moyenne. Plus le X est petit, plus tu critiques souvent, et le stuff comme les caractéristiques peuvent le faire baisser.</p>

<h2>L'Agilité est ta stat de critique</h2>
<p>Voilà la différence clé du Retro : <strong>l'Agilité monte ton taux de coup critique</strong>. Investir en Agilité baisse ta fraction de critique, donc un build Agilité critique nettement plus souvent. C'est l'inverse du Dofus moderne, où l'Agilité ne fait rien pour les critiques. Sur Retro, si tu veux des critiques fiables, l'Agilité fait partie du plan avec le stuff +Coups Critiques.</p>

<h2>Le plafond, et les dommages critiques</h2>
<p>Ton taux de critique ne peut pas dépasser <strong>1/2</strong> (une chance sur deux), peu importe l'Agilité et le stuff que tu empiles. Au-delà, plus de taux est gaspillé. Le bonus de dommages critiques du stuff fait taper tes critiques plus fort mais ne change <em>pas</em> leur fréquence.</p>

<h2>Quand build pour les critiques</h2>
<p>Sur Retro, les critiques paient quand le surplus de dégâts critiques vaut l'Agilité et le stuff dépensés pour atteindre un bon taux. Certains builds foncent à fond dans l'Agilité pour l'esquive et les critiques ; d'autres prennent les critiques en bonus sur un build Force ou Chance. Dans Dofus Fashionista, pondère les Coups Critiques (et l'Agilité) quand ton arme et tes sorts récompensent le critique, et laisse-les bas sinon.</p>

<p><em>Tu build pour les critiques Retro ? <a href="/setup/">Règle tes poids ici.</a></em></p>
''',
                },
                'es': {
                    'title': "Los golpes críticos en Dofus Retro: el sistema 1/X",
                    'desc': "Dofus Retro (1.29) mantiene el sistema antiguo: una fracción 1/X, con tope de 1/2, y la Agilidad sube tu tasa. Cómo construir para golpes críticos.",
                    'lead': "Dofus Retro (1.29) mantiene el sistema de crítico clásico, y no funciona para nada como el Dofus moderno. Así funciona de verdad tu tasa de crítico.",
                    'body': '''
<h2>Cómo funcionan los críticos en Retro</h2>
<p>Dofus Retro (1.29) usa el sistema antiguo: tu tasa de golpe crítico es una <strong>fracción, escrita 1/X</strong>. Un arma o un hechizo a 1/30 critica una vez de cada treinta de media. Cuanto más pequeño el X, más a menudo criticas, y tanto el equipo como las características pueden bajarlo.</p>

<h2>La Agilidad es tu característica de crítico</h2>
<p>Esta es la diferencia clave de Retro: <strong>la Agilidad sube tu tasa de golpe crítico</strong>. Invertir en Agilidad baja tu fracción de crítico, así que un build de Agilidad critica bastante más a menudo. Es lo contrario del Dofus moderno, donde la Agilidad no hace nada por los críticos. En Retro, si quieres críticos fiables, la Agilidad es parte del plan junto al equipo +Golpes Críticos.</p>

<h2>El tope, y el daño crítico</h2>
<p>Tu tasa de crítico no puede pasar de <strong>1/2</strong> (una probabilidad entre dos), por mucha Agilidad y equipo que acumules. Más allá, la tasa de más se desperdicia. El bonus de daño crítico del equipo hace que tus críticos peguen más fuerte pero <em>no</em> cambia su frecuencia.</p>

<h2>Cuándo construir para críticos</h2>
<p>En Retro, los críticos valen la pena cuando el daño crítico extra compensa la Agilidad y el equipo que gastas para alcanzar una buena tasa. Algunos builds se lanzan de lleno a la Agilidad para esquiva y críticos; otros toman los críticos como un extra sobre un build de Fuerza o Suerte. En Dofus Fashionista, pondera los Golpes Críticos (y la Agilidad) cuando tu arma y tus hechizos recompensen el crítico, y déjalos bajos si no.</p>

<p><em>¿Construyes para críticos en Retro? <a href="/setup/">Ajusta tus pesos aquí.</a></em></p>
''',
                },
                'pt': {
                    'title': "Os golpes críticos no Dofus Retro: o sistema 1/X",
                    'desc': "O Dofus Retro (1.29) mantém o sistema antigo: uma fração 1/X, com teto de 1/2, e a Agilidade aumenta sua taxa. Como construir para golpes críticos.",
                    'lead': "O Dofus Retro (1.29) mantém o sistema de crítico clássico, e ele não funciona nada como o Dofus moderno. É assim que sua taxa de crítico funciona de verdade.",
                    'body': '''
<h2>Como os críticos funcionam no Retro</h2>
<p>O Dofus Retro (1.29) usa o sistema antigo: sua taxa de golpe crítico é uma <strong>fração, escrita 1/X</strong>. Uma arma ou feitiço a 1/30 crita uma vez a cada trinta em média. Quanto menor o X, mais você crita, e tanto o equipamento quanto as características podem baixá-lo.</p>

<h2>A Agilidade é o seu atributo de crítico</h2>
<p>Essa é a diferença central do Retro: <strong>a Agilidade aumenta sua taxa de golpe crítico</strong>. Investir em Agilidade baixa sua fração de crítico, então um build de Agilidade crita bem mais vezes. É o contrário do Dofus moderno, onde a Agilidade não faz nada pelos críticos. No Retro, se você quer críticos confiáveis, a Agilidade faz parte do plano junto ao equipamento +Golpes Críticos.</p>

<h2>O teto, e o dano crítico</h2>
<p>Sua taxa de crítico não pode passar de <strong>1/2</strong> (uma chance em duas), não importa quanta Agilidade e equipamento você empilhe. Além disso, a taxa a mais é desperdiçada. O bônus de dano crítico do equipamento faz seus críticos baterem mais forte mas <em>não</em> muda a frequência deles.</p>

<h2>Quando construir para críticos</h2>
<p>No Retro, os críticos valem a pena quando o dano crítico extra compensa a Agilidade e o equipamento que você gasta para alcançar uma boa taxa. Alguns builds vão fundo na Agilidade para fuga e críticos; outros pegam os críticos como um extra sobre um build de Força ou Sorte. No Fashionista, pondere os Golpes Críticos (e a Agilidade) quando sua arma e seus feitiços recompensarem o crítico, e deixe baixos caso contrário.</p>

<p><em>Construindo para críticos no Retro? <a href="/setup/">Ajuste seus pesos aqui.</a></em></p>
''',
                },
                'de': {
                    'title': "Kritische Treffer in Dofus Retro: das 1/X-System",
                    'desc': "Dofus Retro (1.29) behält das alte Kritsystem: ein Bruch 1/X, gedeckelt bei 1/2, und Flinkheit hebt deine Rate. So baust du auf kritische Treffer.",
                    'lead': "Dofus Retro (1.29) behält das klassische Kritsystem, und es funktioniert ganz anders als das moderne Dofus. So funktioniert deine Kritrate wirklich.",
                    'body': '''
<h2>Wie kritische Treffer im Retro funktionieren</h2>
<p>Dofus Retro (1.29) nutzt das alte System: deine kritische Trefferrate ist ein <strong>Bruch, geschrieben 1/X</strong>. Eine Waffe oder ein Zauber mit 1/30 trifft im Schnitt einmal in dreißig kritisch. Je kleiner das X, desto öfter kritierst du, und sowohl Ausrüstung als auch Eigenschaften können es senken.</p>

<h2>Flinkheit ist dein Kritwert</h2>
<p>Das ist der zentrale Retro-Unterschied: <strong>Flinkheit hebt deine kritische Trefferrate</strong>. In Flinkheit zu investieren senkt deinen Kritbruch, also kritiert ein Flinkheits-Build deutlich öfter. Das ist das Gegenteil vom modernen Dofus, wo Flinkheit nichts für Kritische tut. Im Retro gehört Flinkheit zum Plan, zusammen mit +Kritische Treffer aus der Ausrüstung, wenn du zuverlässige Kritische willst.</p>

<h2>Die Deckelung, und der kritische Schaden</h2>
<p>Deine Kritrate kann nicht besser als <strong>1/2</strong> werden (eine Chance von eins zu zwei), egal wie viel Flinkheit und Ausrüstung du stapelst. Darüber hinaus ist mehr Rate verschwendet. Der kritische Schadensbonus der Ausrüstung lässt deine Kritischen härter treffen, ändert aber <em>nicht</em>, wie oft sie landen.</p>

<h2>Wann du auf Kritische baust</h2>
<p>Im Retro lohnen sich Kritische, wenn der zusätzliche kritische Schaden die Flinkheit und Ausrüstung wert ist, die du für eine gute Rate ausgibst. Manche Builds setzen voll auf Flinkheit für Ausweichen und Kritische; andere nehmen Kritische als Bonus auf einem Stärke- oder Glücks-Build mit. Gewichte im Fashionista Kritische Treffer (und Flinkheit), wenn deine Waffe und Zauber den Kritischen belohnen, und lass sie sonst niedrig.</p>

<p><em>Baust du auf Retro-Kritische? <a href="/setup/">Stell hier deine Gewichte ein.</a></em></p>
''',
                },
            },
        },
    },

    # ------------------------------------------------------------------ #
    'vitality-and-hp': {
        'published': '2026-07-22',
        'i18n': {
            'en': {
                'title': 'How much Vitality (HP) do you really need?',
                'desc': "Vitality is the cheapest stat and pure HP, but more is not always better. How to think about HP, the tradeoff it hides, and when to stop stacking it.",
                'lead': "Vitality is the cheapest stat in the game and turns straight into HP, but piling it on is a classic trap. Here is how much you actually need.",
                'body': '''
<h2>What Vitality actually gives you</h2>
<p>Vitality is the simplest stat in Dofus: <strong>one point of Vitality is one hit point</strong>, in every version. It is also the cheapest characteristic to raise, so it is easy to pour points and scrolls into it and watch your HP bar balloon. That is exactly why it needs a second look: cheap and simple does not mean free.</p>

<h2>The hidden tradeoff</h2>
<p>Every point you spend on Vitality is a point you did not spend on damage, resistance or your element. A thousand extra HP you never needed is a thousand points of damage you gave up. HP keeps you alive, but it does not help you win faster, and a fight you drag out is a fight where you take more hits. The goal is enough HP to survive the content you run, not the biggest number possible.</p>

<h2>HP is a buffer, resistance is a shield</h2>
<p>Raw HP is a flat buffer: 3000 HP soaks the same damage whether the hit is big or small. Resistance is different: it cuts a percentage off every hit, so it scales with how hard you are being hit. In tough fights and PvP, a point of resistance often protects you more than a point of HP. A healthy build usually wants both, weighted toward resistance when the incoming damage is high, and toward HP when you just need a bigger cushion.</p>

<h2>How much, and how to set it</h2>
<p>For farming and easy PvM, a modest HP pool is plenty; spend the rest on killing speed. For hard dungeons and PvP, you want a real buffer, but paired with resistance, not instead of it. In the Fashionista, the clean way to handle it is a <strong>minimum</strong>: set the HP floor you want and let the optimizer meet it, then weight vitality low so it does not chase HP you never asked for. That way every extra point goes where it actually changes the fight.</p>

<p><em>Not sure where your HP should land? <a href="/setup/">Set a vitality floor here.</a></em></p>
''',
            },
            'fr': {
                'title': 'De combien de Vitalité (PV) as-tu vraiment besoin ?',
                'desc': "La Vitalité est la stat la moins chère et du PV pur, mais plus n'est pas toujours mieux. Comment penser tes PV et quand arrêter d'en empiler.",
                'lead': "La Vitalité est la caractéristique la moins chère du jeu et se transforme directement en PV, mais en empiler à outrance est un piège classique. Voici ce qu'il te faut vraiment.",
                'body': '''
<h2>Ce que donne vraiment la Vitalité</h2>
<p>La Vitalité est la stat la plus simple de Dofus : <strong>un point de Vitalité, c'est un point de vie</strong>, dans toutes les versions. C'est aussi la caractéristique la moins chère à monter, donc c'est facile d'y verser des points et des parchemins et de voir sa barre de PV gonfler. C'est justement pour ça qu'elle mérite un second regard : pas chère et simple ne veut pas dire gratuite.</p>

<h2>Le compromis caché</h2>
<p>Chaque point mis en Vitalité est un point que tu n'as pas mis en dégâts, en résistance ou dans ton élément. Mille PV en trop dont tu n'avais pas besoin, ce sont mille points de dégâts abandonnés. Les PV te gardent en vie, mais ils ne t'aident pas à gagner plus vite, et un combat qui traîne est un combat où tu prends plus de coups. Le but, c'est assez de PV pour survivre au contenu que tu fais, pas le plus gros chiffre possible.</p>

<h2>Les PV sont un tampon, la résistance un bouclier</h2>
<p>Les PV bruts sont un tampon fixe : 3000 PV encaissent la même chose que le coup soit gros ou petit. La résistance, c'est différent : elle retire un pourcentage à chaque coup, donc elle scale avec la force des coups que tu reçois. Dans les combats velus et en PvP, un point de résistance te protège souvent plus qu'un point de PV. Un build sain veut généralement les deux, penché vers la résistance quand les dégâts entrants sont élevés, et vers les PV quand tu as juste besoin d'un plus gros matelas.</p>

<h2>Combien, et comment le régler</h2>
<p>Pour le farm et le PvM tranquille, un réservoir de PV modeste suffit largement ; mets le reste dans la vitesse de kill. Pour les donjons durs et le PvP, tu veux un vrai matelas, mais couplé à de la résistance, pas à la place. Dans Dofus Fashionista, la façon propre de gérer ça, c'est un <strong>minimum</strong> : fixe le plancher de PV que tu veux, laisse l'optimiseur l'atteindre, puis pondère la vitalité bas pour qu'elle ne coure pas après des PV que t'as pas demandés. Comme ça, chaque point en trop va là où il change vraiment le combat.</p>

<p><em>Tu ne sais pas où placer tes PV ? <a href="/setup/">Fixe un plancher de vitalité ici.</a></em></p>
''',
            },
            'es': {
                'title': '¿Cuánta Vitalidad (PdV) necesitas de verdad?',
                'desc': "La Vitalidad es la característica más barata y PdV puro, pero más no siempre es mejor. Cómo pensar tus PdV, la trampa que esconden y cuándo parar.",
                'lead': "La Vitalidad es la característica más barata del juego y se convierte directamente en PdV, pero acumularla sin freno es una trampa clásica. Aquí está lo que de verdad necesitas.",
                'body': '''
<h2>Qué te da de verdad la Vitalidad</h2>
<p>La Vitalidad es la característica más simple de Dofus: <strong>un punto de Vitalidad es un punto de vida</strong>, en todas las versiones. También es la característica más barata de subir, así que es fácil verter puntos y pergaminos en ella y ver tu barra de PdV inflarse. Justo por eso merece una segunda mirada: barata y simple no significa gratis.</p>

<h2>El sacrificio oculto</h2>
<p>Cada punto que pones en Vitalidad es un punto que no pusiste en daño, resistencia o tu elemento. Mil PdV de más que no necesitabas son mil puntos de daño que dejaste ir. Los PdV te mantienen vivo, pero no te ayudan a ganar más rápido, y un combate que se alarga es un combate donde recibes más golpes. El objetivo son suficientes PdV para sobrevivir al contenido que haces, no el número más grande posible.</p>

<h2>Los PdV son un colchón, la resistencia un escudo</h2>
<p>Los PdV puros son un colchón fijo: 3000 PdV aguantan lo mismo sea el golpe grande o pequeño. La resistencia es distinta: quita un porcentaje a cada golpe, así que escala con la fuerza de lo que recibes. En combates duros y en PvP, un punto de resistencia suele protegerte más que un punto de PdV. Un build sano normalmente quiere ambos, inclinado hacia la resistencia cuando el daño entrante es alto, y hacia los PdV cuando solo necesitas un colchón más grande.</p>

<h2>Cuánta, y cómo ajustarla</h2>
<p>Para farmear y PvM tranquilo, una reserva de PdV modesta sobra; pon el resto en velocidad de kill. Para mazmorras duras y PvP, quieres un colchón real, pero junto a resistencia, no en su lugar. En Dofus Fashionista, la forma limpia de manejarlo es un <strong>mínimo</strong>: fija el suelo de PdV que quieres, deja que el optimizador lo alcance, y luego pondera la vitalidad baja para que no persiga PdV que no pediste. Así, cada punto de más va donde de verdad cambia el combate.</p>

<p><em>¿No sabes dónde dejar tus PdV? <a href="/setup/">Fija un suelo de vitalidad aquí.</a></em></p>
''',
            },
            'pt': {
                'title': 'De quanta Vitalidade (PV) você precisa de verdade?',
                'desc': "A Vitalidade é o atributo mais barato e PV puro, mas mais nem sempre é melhor. Como pensar seus PV, a armadilha que eles escondem, e quando parar de acumular.",
                'lead': "A Vitalidade é o atributo mais barato do jogo e vira PV diretamente, mas empilhá-la sem freio é uma armadilha clássica. Aqui está o que você realmente precisa.",
                'body': '''
<h2>O que a Vitalidade realmente dá</h2>
<p>A Vitalidade é o atributo mais simples de Dofus: <strong>um ponto de Vitalidade é um ponto de vida</strong>, em todas as versões. Também é o atributo mais barato de subir, então é fácil despejar pontos e pergaminhos nela e ver sua barra de PV inflar. É justamente por isso que ela merece um segundo olhar: barata e simples não quer dizer de graça.</p>

<h2>A troca escondida</h2>
<p>Cada ponto que você põe em Vitalidade é um ponto que não pôs em dano, resistência ou no seu elemento. Mil PV a mais de que você não precisava são mil pontos de dano que você abriu mão. Os PV te mantêm vivo, mas não te ajudam a ganhar mais rápido, e um combate que se arrasta é um combate onde você toma mais golpes. O objetivo é PV suficiente para sobreviver ao conteúdo que você faz, não o maior número possível.</p>

<h2>PV é um colchão, resistência é um escudo</h2>
<p>PV puro é um colchão fixo: 3000 PV aguentam a mesma coisa seja o golpe grande ou pequeno. A resistência é diferente: tira uma porcentagem de cada golpe, então escala com a força do que você recebe. Em combates difíceis e no PvP, um ponto de resistência costuma te proteger mais que um ponto de PV. Um build saudável geralmente quer os dois, pendendo para a resistência quando o dano recebido é alto, e para os PV quando você só precisa de um colchão maior.</p>

<h2>Quanta, e como ajustar</h2>
<p>Para farm e PvM tranquilo, uma reserva de PV modesta já basta; ponha o resto na velocidade de kill. Para masmorras difíceis e PvP, você quer um colchão de verdade, mas junto com resistência, não no lugar dela. No Fashionista, o jeito limpo de lidar com isso é um <strong>mínimo</strong>: fixe o piso de PV que você quer, deixe o otimizador alcançá-lo, e depois pondere a vitalidade baixa para que ela não persiga PV que você não pediu. Assim, cada ponto a mais vai onde de fato muda o combate.</p>

<p><em>Não sabe onde deixar seus PV? <a href="/setup/">Fixe um piso de vitalidade aqui.</a></em></p>
''',
            },
            'de': {
                'title': 'Wie viel Vitalität (LP) brauchst du wirklich?',
                'desc': "Vitalität ist der billigste Wert und pure LP, aber mehr ist nicht immer besser. Wie du über LP nachdenkst und wann du aufhörst zu stapeln.",
                'lead': "Vitalität ist der billigste Wert im Spiel und wird direkt zu LP, aber sie hemmungslos zu stapeln ist eine klassische Falle. Hier steht, wie viel du wirklich brauchst.",
                'body': '''
<h2>Was Vitalität dir wirklich gibt</h2>
<p>Vitalität ist der einfachste Wert in Dofus: <strong>ein Punkt Vitalität ist ein Lebenspunkt</strong>, in jeder Version. Sie ist auch die billigste Eigenschaft zum Steigern, also ist es leicht, Punkte und Schriftrollen hineinzukippen und die LP-Leiste anschwellen zu sehen. Genau deshalb lohnt ein zweiter Blick: billig und einfach heißt nicht kostenlos.</p>

<h2>Die versteckte Abwägung</h2>
<p>Jeder Punkt in Vitalität ist ein Punkt, den du nicht in Schaden, Resistenz oder dein Element gesteckt hast. Tausend überschüssige LP, die du nie gebraucht hast, sind tausend Schadenspunkte, die du aufgegeben hast. LP halten dich am Leben, aber sie helfen dir nicht, schneller zu gewinnen, und ein Kampf, der sich zieht, ist ein Kampf, in dem du mehr Treffer kassierst. Das Ziel sind genug LP, um den Content zu überstehen, den du spielst, nicht die größtmögliche Zahl.</p>

<h2>LP sind ein Puffer, Resistenz ist ein Schild</h2>
<p>Rohe LP sind ein fester Puffer: 3000 LP schlucken dasselbe, ob der Treffer groß oder klein ist. Resistenz ist anders: sie nimmt jedem Treffer einen Prozentsatz weg, also skaliert sie damit, wie hart du getroffen wirst. In harten Kämpfen und im PvP schützt dich ein Punkt Resistenz oft mehr als ein Punkt LP. Ein gesunder Build will meist beides, mit Neigung zur Resistenz, wenn der eingehende Schaden hoch ist, und zu LP, wenn du einfach ein größeres Polster brauchst.</p>

<h2>Wie viel, und wie du es einstellst</h2>
<p>Zum Farmen und für lockeres PvM reicht ein bescheidener LP-Vorrat locker; steck den Rest in Tötungsgeschwindigkeit. Für harte Dungeons und PvP willst du ein echtes Polster, aber gepaart mit Resistenz, nicht statt ihr. Im Fashionista ist der saubere Weg ein <strong>Minimum</strong>: leg den LP-Boden fest, den du willst, lass den Optimierer ihn erreichen, und gewichte Vitalität dann niedrig, damit sie keinen LP hinterherjagt, den du nie verlangt hast. So geht jeder zusätzliche Punkt dorthin, wo er den Kampf wirklich verändert.</p>

<p><em>Unsicher, wo deine LP landen sollen? <a href="/setup/">Leg hier einen Vitalitäts-Boden fest.</a></em></p>
''',
            },
        },
    },

    # ------------------------------------------------------------------ #
    'prospecting-and-drops': {
        'published': '2026-07-22',
        'i18n': {
            'en': {
                'title': 'Prospecting and drop rates: how to actually get the loot',
                'desc': "Every drop rate you see is at 100 prospecting. Here is how it scales your real odds, where to get it, and when it is worth building for.",
                'lead': "Every drop rate in the encyclopedia is measured at 100 prospecting. Here is how it scales your real odds, where it comes from, and when to build for it.",
                'body': '''
<h2>What prospecting actually does</h2>
<p>Prospecting (PP) is the stat that decides your chance to drop an item or resource from a monster. Every character starts at <strong>100 prospecting</strong> (120 for Enutrofs on Dofus Retro), and that is the baseline every drop rate is quoted at. When the <a href="/encyclopedia/">encyclopedia</a> says an item drops at 1%, that is the chance at 100 PP. Prospecting also raises the Kamas monsters drop, so it pays for itself while you farm.</p>

<h2>How it scales your real odds</h2>
<p>Drop chance scales linearly with prospecting: <strong>your chance = the base rate times your PP divided by 100</strong>. So 200 PP doubles every drop rate on the page, 300 PP triples it, and so on. A 1% item becomes 2% at 200 PP. That is why dedicated farmers stack prospecting: it multiplies every drop in the fight at once, not just one.</p>

<h2>Where prospecting comes from</h2>
<p>On top of that base, every 10 Chance adds 1 prospecting on Dofus 3, Dofus 3 Beta, Dofus 2 and Dofus Retro. Dofus Touch is the exception: Chance gives none there, but you get a third of your level instead. The rest comes from gear: rings, cloaks, some sets and Dofus all carry prospecting, and a focused farming set can push well past 1000 PP. In the Fashionista, Prospecting is a stat you can weight like any other: crank it for a farming build, and leave it at zero when you are building to fight so the optimizer spends those slots on damage or survival instead.</p>

<h2>The catches worth knowing</h2>
<p>A few rules shape how much prospecting helps. On modern Dofus, if you and the monster are more than 50 levels apart, prospecting stops counting, so heavily over-leveling a zone throws your farming edge away. In a group, drops are split among the party, so it helps to bring at least one strong prospector along. Temporary boosts like the Almanax, challenges and seasonal events multiply your base rate on top of prospecting. Dofus Retro keeps the classic behavior, without the modern level-gap rule. Whatever the version, the encyclopedia rate is your starting point and your prospecting does the rest.</p>

<p><em>Building a farmer? <a href="/setup/">Weight prospecting here.</a></em></p>
''',
            },
            'fr': {
                'title': 'Prospection et taux de drop : comment vraiment obtenir le butin',
                'desc': "Chaque taux de drop affiché est donné à 100 de prospection. Voici comment elle change tes vraies chances, d'où elle vient, et quand la monter.",
                'lead': "Chaque taux de drop de l'encyclopédie est mesuré à 100 de prospection. Voici comment elle change tes vraies chances, d'où elle vient, et quand la monter.",
                'body': '''
<h2>Ce que fait vraiment la prospection</h2>
<p>La prospection (PP) est la stat qui décide de ta chance de dropper un objet ou une ressource sur un monstre. Chaque personnage démarre à <strong>100 de prospection</strong> (120 pour les Enutrofs sur Dofus Retro), et c'est la base à laquelle tous les taux de drop sont donnés. Quand l'<a href="/encyclopedia/">encyclopédie</a> dit qu'un objet drop à 1%, c'est la chance à 100 PP. La prospection augmente aussi les Kamas lâchés par les monstres, donc elle se rentabilise pendant que tu farmes.</p>

<h2>Comment elle change tes vraies chances</h2>
<p>La chance de drop est linéaire avec la prospection : <strong>ta chance = le taux de base fois ta PP divisée par 100</strong>. Donc 200 PP double tous les taux de la page, 300 PP les triple, et ainsi de suite. Un objet à 1% passe à 2% avec 200 PP. C'est pour ça que les farmeurs dédiés empilent la prospection : elle multiplie tous les drops du combat d'un coup, pas juste un.</p>

<h2>D'où vient la prospection</h2>
<p>En plus de cette base, chaque tranche de 10 points de Chance te donne 1 point de prospection sur Dofus 3, Dofus 3 Beta, Dofus 2 et Dofus Retro. Dofus Touch fait exception : la Chance n'y donne rien, mais tu gagnes un tiers de ton niveau à la place. Le reste vient du stuff : anneaux, capes, certaines panoplies et Dofus portent tous de la prospection, et un stuff de farm concentré peut dépasser largement 1000 PP. Dans Dofus Fashionista, la Prospection est une stat que tu pondères comme les autres : monte-la à fond pour un build de farm, et laisse-la à zéro quand tu construis pour taper, pour que l'optimiseur dépense ces emplacements en dégâts ou en survie.</p>

<h2>Les pièges à connaître</h2>
<p>Quelques règles encadrent l'effet de la prospection. Sur le Dofus moderne, si toi et le monstre avez plus de 50 niveaux d'écart, la prospection ne compte plus : sur-monter en niveau une zone jette ton avantage de farm à la poubelle. En groupe, les drops se répartissent sur l'équipe, donc ça aide d'emmener au moins un bon prospecteur. Les boosts temporaires comme l'Almanax, les challenges et les événements multiplient ton taux de base par-dessus la prospection. Dofus Retro garde le comportement classique, sans la règle d'écart de niveau moderne. Peu importe la version, le taux de l'encyclopédie est ton point de départ, et ta prospection fait le reste.</p>

<p><em>Tu montes un farmeur ? <a href="/setup/">Pondère la prospection ici.</a></em></p>
''',
            },
            'es': {
                'title': 'Prospección y tasas de drop: cómo conseguir el botín de verdad',
                'desc': "Cada tasa de drop que ves es a 100 de prospección. Aquí tienes cómo cambia tus probabilidades reales, de dónde sale, y cuándo subirla.",
                'lead': "Cada tasa de drop de la enciclopedia se mide a 100 de prospección. Aquí tienes cómo cambia tus probabilidades reales, de dónde sale, y cuándo subirla.",
                'body': '''
<h2>Qué hace de verdad la prospección</h2>
<p>La prospección (PP) es la característica que decide tu probabilidad de obtener un objeto o recurso al derrotar a un monstruo. Cada personaje empieza con <strong>100 de prospección</strong> (120 para los Anutrofs en Dofus Retro), y esa es la base a la que se dan todas las tasas de drop. Cuando la <a href="/encyclopedia/">enciclopedia</a> dice que un objeto cae al 1%, esa es la probabilidad a 100 PP. La prospección también sube los Kamas que sueltan los monstruos, así que se rentabiliza mientras farmeas.</p>

<h2>Cómo cambia tus probabilidades reales</h2>
<p>La probabilidad de drop es lineal con la prospección: <strong>tu probabilidad = la tasa base por tu PP dividida entre 100</strong>. Así que 200 PP duplica todas las tasas de la página, 300 PP las triplica, y así. Un objeto al 1% pasa al 2% con 200 PP. Por eso los farmeros dedicados acumulan prospección: multiplica todos los drops del combate a la vez, no solo uno.</p>

<h2>De dónde sale la prospección</h2>
<p>Además de esa base, cada 10 puntos de Suerte te dan 1 punto de prospección en Dofus 3, Dofus 3 Beta, Dofus 2 y Dofus Retro. Dofus Touch es la excepción: ahí la Suerte no da nada, pero a cambio ganas un tercio de tu nivel. El resto viene del equipo: anillos, capas, algunos sets y Dofus llevan prospección, y un set de farmeo concentrado puede pasar de largo los 1000 PP. En Dofus Fashionista, la Prospección es una característica que ponderas como las demás: súbela al máximo para un build de farmeo, y déjala a cero cuando construyes para pegar, para que el optimizador gaste esas ranuras en daño o supervivencia.</p>

<h2>Los detalles que conviene saber</h2>
<p>Unas cuantas reglas moldean cuánto ayuda la prospección. En el Dofus moderno, si tú y el monstruo tenéis más de 50 niveles de diferencia, la prospección deja de contar, así que sobrepasar de nivel una zona tira tu ventaja de farmeo. En grupo, los drops se reparten por el equipo, así que ayuda llevar al menos un buen prospector. Los boosts temporales como el Almanax, los retos y los eventos multiplican tu tasa base por encima de la prospección. Dofus Retro mantiene el comportamiento clásico, sin la regla moderna de diferencia de nivel. Sea cual sea la versión, la tasa de la enciclopedia es tu punto de partida, y tu prospección hace el resto.</p>

<p><em>¿Montas un farmero? <a href="/setup/">Pondera la prospección aquí.</a></em></p>
''',
            },
            'pt': {
                'title': 'Prospecção e taxas de drop: como conseguir o loot de verdade',
                'desc': "Cada taxa de drop que você vê é a 100 de prospecção. Aqui está como ela muda suas chances reais, de onde vem, e quando subir.",
                'lead': "Cada taxa de drop da enciclopédia é medida a 100 de prospecção. Aqui está como ela muda suas chances reais, de onde vem, e quando subir.",
                'body': '''
<h2>O que a prospecção faz de verdade</h2>
<p>A prospecção (PP) é o atributo que decide sua chance de dropar um item ou recurso de um monstro. Cada personagem começa com <strong>100 de prospecção</strong> (120 para os Enutrofs no Dofus Retro), e essa é a base em que todas as taxas de drop são dadas. Quando a <a href="/encyclopedia/">enciclopédia</a> diz que um item cai a 1%, essa é a chance a 100 PP. A prospecção também aumenta os Kamas que os monstros soltam, então ela se paga enquanto você farma.</p>

<h2>Como ela muda suas chances reais</h2>
<p>A chance de drop é linear com a prospecção: <strong>sua chance = a taxa base vezes sua PP dividida por 100</strong>. Então 200 PP dobra todas as taxas da página, 300 PP triplica, e assim por diante. Um item a 1% vira 2% com 200 PP. É por isso que os farmadores dedicados empilham prospecção: ela multiplica todos os drops do combate de uma vez, não só um.</p>

<h2>De onde vem a prospecção</h2>
<p>Além dessa base, cada 10 pontos de Sorte te dão 1 ponto de prospecção no Dofus 3, Dofus 3 Beta, Dofus 2 e Dofus Retro. O Dofus Touch é a exceção: lá a Sorte não dá nada, mas em compensação você ganha um terço do seu nível. O resto vem do equipamento: anéis, capas, alguns conjuntos e Dofus carregam prospecção, e um set de farm concentrado pode passar bem dos 1000 PP. No Fashionista, a Prospecção é um atributo que você pondera como os outros: bote no máximo para um build de farm, e deixe em zero quando você constrói para bater, para que o otimizador gaste esses espaços em dano ou sobrevivência.</p>

<h2>As pegadinhas que vale saber</h2>
<p>Algumas regras moldam o quanto a prospecção ajuda. No Dofus moderno, se você e o monstro têm mais de 50 níveis de diferença, a prospecção para de contar, então passar muito do nível de uma zona joga fora sua vantagem de farm. Em grupo, os drops se distribuem pela equipe, então ajuda levar pelo menos um bom prospector. Os boosts temporários como o Almanax, os desafios e os eventos multiplicam sua taxa base por cima da prospecção. O Dofus Retro mantém o comportamento clássico, sem a regra moderna de diferença de nível. Seja qual for a versão, a taxa da enciclopédia é seu ponto de partida, e sua prospecção faz o resto.</p>

<p><em>Montando um farmador? <a href="/setup/">Pondere a prospecção aqui.</a></em></p>
''',
            },
            'de': {
                'title': 'Prospektion und Drop-Raten: wie du die Beute wirklich bekommst',
                'desc': "Jede Drop-Rate, die du siehst, gilt bei 100 Prospektion. Hier steht, wie sie deine echten Chancen skaliert, woher sie kommt und wann sie sich lohnt.",
                'lead': "Jede Drop-Rate in der Enzyklopädie gilt bei 100 Prospektion. Hier steht, wie sie deine echten Chancen skaliert, woher sie kommt und wann sie sich lohnt.",
                'body': '''
<h2>Was Prospektion wirklich macht</h2>
<p>Prospektion (PP) ist der Wert, der deine Chance bestimmt, einen Gegenstand oder eine Ressource von einem Monster zu droppen. Jede Figur startet mit <strong>100 Prospektion</strong> (Enutrofs beginnen in Dofus Retro mit 120), und das ist die Basis, auf die sich jede Drop-Rate bezieht. Wenn die <a href="/encyclopedia/">Enzyklopädie</a> sagt, ein Gegenstand droppt zu 1%, ist das die Chance bei 100 PP. Prospektion erhöht auch die Kamas, die Monster fallen lassen, also zahlt sie sich beim Farmen von selbst aus.</p>

<h2>Wie sie deine echten Chancen skaliert</h2>
<p>Die Drop-Chance skaliert linear mit der Prospektion: <strong>deine Chance = die Basisrate mal deine PP geteilt durch 100</strong>. Also verdoppelt 200 PP jede Rate auf der Seite, 300 PP verdreifacht sie, und so weiter. Ein Gegenstand mit 1% wird bei 200 PP zu 2%. Deshalb stapeln dedizierte Farmer Prospektion: sie vervielfacht alle Drops des Kampfes auf einmal, nicht nur einen.</p>

<h2>Woher Prospektion kommt</h2>
<p>Zu dieser Basis kommt in Dofus 3, Dofus 3 Beta, Dofus 2 und Dofus Retro 1 Prospektion pro 10 Glück hinzu. Dofus Touch ist die Ausnahme: Dort bringt Glück nichts, dafür bekommst du ein Drittel deiner Stufe obendrauf. Der Rest kommt von der Ausrüstung: Ringe, Umhänge, manche Sets und Dofus tragen Prospektion, und ein gezieltes Farm-Set kann deutlich über 1000 PP kommen. Im Fashionista ist Prospektion ein Wert, den du wie jeden anderen gewichtest: dreh ihn hoch für einen Farm-Build, und lass ihn bei null, wenn du zum Kämpfen baust, damit der Optimierer diese Plätze in Schaden oder Überleben steckt.</p>

<h2>Die Fallstricke, die du kennen solltest</h2>
<p>Ein paar Regeln bestimmen, wie viel Prospektion bringt. Im modernen Dofus zählt Prospektion nicht mehr, wenn zwischen dir und dem Monster mehr als 50 Stufen liegen, also wirft starkes Überleveln einer Zone deinen Farm-Vorteil weg. In einer Gruppe verteilen sich die Drops auf das Team, also hilft es, mindestens einen starken Prospektor dabeizuhaben. Zeitweise Boni wie der Almanax, Herausforderungen und saisonale Events vervielfachen deine Basisrate zusätzlich zur Prospektion. Dofus Retro behält das klassische Verhalten, ohne die moderne Stufen-Abstands-Regel. Egal welche Version, die Rate der Enzyklopädie ist dein Startpunkt, und deine Prospektion macht den Rest.</p>

<p><em>Baust du einen Farmer? <a href="/setup/">Gewichte hier die Prospektion.</a></em></p>
''',
            },
        },
    },

    # ------------------------------------------------------------------ #
    'set-bonuses': {
        'published': '2026-07-22',
        'i18n': {
            'en': {
                'title': 'Set bonuses: how panoplies power up your build',
                'desc': "Wear several items from the same set and you unlock bonus stats that grow with each piece. How set bonuses work, and when to chase a full set.",
                'lead': "Wear several items from the same set and you unlock bonus stats that grow with each piece. Here's how they work, and when a full set beats mixing.",
                'body': '''
<h2>What a set bonus actually is</h2>
<p>A set (panoply) is a group of items designed to be worn together. Equip two or more pieces of the same set and the game hands you <strong>bonus stats on top of the items themselves</strong>. Those bonuses are free value: you get them just for wearing pieces that already occupy your slots. It is why sets are the backbone of most builds.</p>

<h2>More pieces, bigger bonus, less freedom</h2>
<p>Set bonuses scale with the number of pieces you wear: two items give a small bonus, and it grows at three, four, five and beyond, usually jumping hard on the last piece or two. The catch is the tradeoff. Every slot you commit to a set is a slot you cannot fill with a better standalone item. A full set can be amazing, or it can force weak pieces just to reach the top bonus. The sweet spot is often a <strong>partial set</strong>: enough pieces for a meaningful bonus, the rest of your slots free for best-in-slot gear.</p>

<h2>Every version has its own sets</h2>
<p>Sets and their bonuses are not the same across Dofus versions. [[versions:sets]] each have their own sets, their own piece counts and their own bonus values, because each is effectively its own game. The Fashionista loads the correct set data for the version you picked, so a Retro build is judged on Retro sets, not modern ones.</p>

<h2>A few sets take instead of giving</h2>
<p>Not every set bonus is a bonus. One set, Cire Momore's Curse, <strong>caps a stat</strong> rather than raising it, and the ceiling drops the more pieces you wear. On Dofus 3 and the beta, two pieces hold you to 4 MP, 4 range and 4 summons, and the full six take that down to <strong>2 MP</strong>, below the 3 you start the game with. In exchange it hands you enormous power, initiative and resistance. That is a deliberate trade, not a bug, and it is why you sometimes meet a heavily geared character crawling across the map. Retro and Touch have no set like it: the Curse lives in Dofus 3, the beta and Dofus 2, and Dofus 2 has its own ceilings. The optimizer applies the cap, so if you lock those pieces in you will see the reduced MP in your result instead of a number the game would never hand you.</p>

<h2>Let the tool do the set math</h2>
<p>You almost never have to plan sets by hand. The optimizer already knows every set bonus and weighs it against mixing individual items: if wearing four pieces of a set beats four separate best-in-slot items for your goals, it picks the set; if not, it mixes. Set your stat priorities, run it, and check the result. Want to see the difference a set makes? Build one version, then use the <a href="/choose_compare_sets/">comparator</a> to put a set-heavy build next to a mixed one and see exactly what each stat costs.</p>

<p><em>Curious what sets fit your goals? <a href="/setup/">Build it here.</a></em></p>
''',
            },
            'fr': {
                'title': 'Les bonus de panoplie : comment ils boostent ton build',
                'desc': "Porte plusieurs items d'une même panoplie et tu débloques des bonus qui grandissent à chaque pièce. Comment ça marche, et quand viser la panoplie complète.",
                'lead': "Porte plusieurs items d'une même panoplie et tu débloques des bonus qui grandissent à chaque pièce. Comment ça marche, et quand la panoplie complète bat le mix.",
                'body': '''
<h2>Un bonus de panoplie, c'est quoi au juste</h2>
<p>Une panoplie (set) est un groupe d'items pensés pour être portés ensemble. Équipe deux pièces ou plus d'une même panoplie et le jeu te file <strong>des stats bonus en plus des items eux-mêmes</strong>. Ces bonus sont de la valeur gratuite : tu les as juste en portant des pièces qui occupent déjà tes emplacements. C'est pour ça que les panoplies sont la colonne vertébrale de la plupart des builds.</p>

<h2>Plus de pièces, plus de bonus, moins de liberté</h2>
<p>Le bonus de panoplie grandit avec le nombre de pièces portées : deux items donnent un petit bonus, et il monte à trois, quatre, cinq et au-delà, avec souvent un gros saut sur la ou les dernières pièces. Le piège, c'est le compromis. Chaque emplacement que tu réserves à une panoplie est un emplacement que tu ne peux pas remplir avec un meilleur item isolé. Une panoplie complète peut être énorme, ou t'imposer des pièces faibles juste pour atteindre le dernier palier. Le bon équilibre est souvent une <strong>panoplie partielle</strong> : assez de pièces pour un bonus qui compte, le reste de tes emplacements libre pour du meilleur item par slot.</p>

<h2>Chaque version a ses propres panoplies</h2>
<p>Les panoplies et leurs bonus ne sont pas les mêmes d'une version de Dofus à l'autre. [[versions:sets]] ont chacun leurs panoplies, leurs nombres de pièces et leurs valeurs de bonus, parce que chacun est en pratique son propre jeu. Dofus Fashionista charge les bonnes données de panoplie pour la version que tu as choisie, donc un build Retro est jugé sur les panoplies Retro, pas les modernes.</p>

<h2>Certaines panoplies prennent au lieu de donner</h2>
<p>Tous les bonus de panoplie n'en sont pas. Une panoplie, la Malédiction de Cire Momore, <strong>plafonne</strong> une stat au lieu de l'augmenter, et le plafond baisse à mesure que tu ajoutes des pièces. Sur Dofus 3 et la bêta, deux pièces te bloquent à 4 PM, 4 de portée et 4 invocations, et les six te font tomber à <strong>2 PM</strong>, sous les 3 avec lesquels tu commences le jeu. En échange, elle donne une puissance, une initiative et des résistances énormes. C'est un choix assumé, pas un bug, et c'est pour ça qu'on croise parfois un personnage très équipé qui rampe sur la map. Retro et Touch n'ont aucune panoplie de ce genre : la Malédiction est sur Dofus 3, la bêta et Dofus 2, et Dofus 2 a ses propres plafonds. L'optimiseur applique la règle, donc si tu verrouilles ces pièces tu verras les PM réduits dans ton résultat plutôt qu'un chiffre que le jeu ne te donnerait jamais.</p>

<h2>Laisse l'outil faire le calcul des panoplies</h2>
<p>Tu n'as presque jamais à planifier les panoplies à la main. L'optimiseur connaît déjà chaque bonus de panoplie et l'arbitre contre le mix d'items isolés : si porter quatre pièces d'une panoplie bat quatre meilleurs items séparés pour tes objectifs, il prend la panoplie ; sinon, il mixe. Règle tes priorités de stats, lance, et regarde le résultat. Tu veux voir la différence qu'apporte une panoplie ? Construis une version, puis utilise le <a href="/choose_compare_sets/">comparateur</a> pour mettre un build à grosse panoplie à côté d'un build mixé et voir exactement ce que coûte chaque stat.</p>

<p><em>Curieux de savoir quelles panoplies collent à tes objectifs ? <a href="/setup/">Construis-le ici.</a></em></p>
''',
            },
            'es': {
                'title': 'Los bonus de set: cómo los sets potencian tu build',
                'desc': "Lleva varios objetos de un mismo set y desbloqueas bonus que crecen con cada pieza. Cómo funcionan, y cuándo vale la pena el set completo.",
                'lead': "Lleva varios objetos de un mismo set y desbloqueas bonus que crecen con cada pieza. Cómo funcionan, y cuándo el set completo gana al mix.",
                'body': '''
<h2>Qué es de verdad un bonus de set</h2>
<p>Un set (panoplia) es un grupo de objetos pensados para llevarse juntos. Equipa dos piezas o más del mismo set y el juego te da <strong>características extra además de los propios objetos</strong>. Esos bonus son valor gratis: los tienes solo por llevar piezas que ya ocupan tus ranuras. Por eso los sets son la columna vertebral de casi todos los builds.</p>

<h2>Más piezas, más bonus, menos libertad</h2>
<p>El bonus de set crece con el número de piezas que llevas: dos objetos dan un bonus pequeño, y sube en tres, cuatro, cinco y más, normalmente con un gran salto en la última pieza o dos. La trampa es el compromiso. Cada ranura que reservas a un set es una ranura que no puedes llenar con un mejor objeto suelto. Un set completo puede ser brutal, o forzarte piezas flojas solo para llegar al último escalón. El punto justo suele ser un <strong>set parcial</strong>: suficientes piezas para un bonus que importe, y el resto de tus ranuras libres para lo mejor de cada una.</p>

<h2>Cada versión tiene sus propios sets</h2>
<p>Los sets y sus bonus no son iguales de una versión de Dofus a otra. [[versions:sets]] tienen cada uno sus sets, sus números de piezas y sus valores de bonus, porque cada uno es en la práctica su propio juego. Dofus Fashionista carga los datos de set correctos para la versión que elegiste, así que un build Retro se juzga con sets Retro, no modernos.</p>

<h2>Algunos sets quitan en vez de dar</h2>
<p>No todos los bonus de set son un bonus. Un set, la Maldición de Cire Momore, <strong>limita</strong> una característica en lugar de subirla, y el tope baja cuantas más piezas llevas. En Dofus 3 y la beta, con dos piezas te quedas en 4 PM, 4 de alcance y 4 invocaciones, y con las seis bajas a <strong>2 PM</strong>, por debajo de los 3 con los que empiezas el juego. A cambio te da una potencia, una iniciativa y unas resistencias enormes. Es un intercambio buscado, no un fallo, y por eso a veces te cruzas con un personaje muy equipado arrastrándose por el mapa. Retro y Touch no tienen ningún set así: la Maldición está en Dofus 3, la beta y Dofus 2, y Dofus 2 tiene sus propios topes. El optimizador aplica el límite, así que si aseguras esas piezas verás los PM reducidos en tu resultado y no una cifra que el juego nunca te daría.</p>

<h2>Deja que la herramienta haga las cuentas</h2>
<p>Casi nunca tienes que planear los sets a mano. El optimizador ya conoce cada bonus de set y lo compara con mezclar objetos sueltos: si llevar cuatro piezas de un set gana a cuatro mejores objetos por separado para tus objetivos, elige el set; si no, mezcla. Ajusta tus prioridades de características, ejecútalo y mira el resultado. ¿Quieres ver la diferencia que hace un set? Construye una versión y luego usa el <a href="/choose_compare_sets/">comparador</a> para poner un build con mucho set al lado de uno mixto y ver exactamente lo que cuesta cada característica.</p>

<p><em>¿Con curiosidad por qué sets encajan con tus objetivos? <a href="/setup/">Constrúyelo aquí.</a></em></p>
''',
            },
            'pt': {
                'title': 'Os bônus de conjunto: como os conjuntos turbinam seu build',
                'desc': "Use vários itens de um mesmo conjunto e você desbloqueia bônus que crescem a cada peça. Como funcionam, e quando vale a pena o conjunto completo.",
                'lead': "Use vários itens de um mesmo conjunto e você desbloqueia bônus que crescem a cada peça. Como funcionam, e quando o conjunto completo ganha do mix.",
                'body': '''
<h2>O que é de verdade um bônus de conjunto</h2>
<p>Um conjunto é um grupo de itens pensados para serem usados juntos. Equipe duas peças ou mais do mesmo conjunto e o jogo te dá <strong>atributos extras além dos próprios itens</strong>. Esses bônus são valor de graça: você os tem só por usar peças que já ocupam seus espaços. É por isso que os conjuntos são a espinha dorsal da maioria dos builds.</p>

<h2>Mais peças, mais bônus, menos liberdade</h2>
<p>O bônus de conjunto cresce com o número de peças que você usa: dois itens dão um bônus pequeno, e ele sobe em três, quatro, cinco e além, geralmente com um grande salto na última peça ou duas. A pegadinha é o compromisso. Cada espaço que você reserva para um conjunto é um espaço que não pode preencher com um item avulso melhor. Um conjunto completo pode ser incrível, ou forçar você a usar peças fracas só para chegar ao último degrau. O ponto ideal costuma ser um <strong>conjunto parcial</strong>: peças suficientes para um bônus que importe, e o resto dos seus espaços livre para o melhor item de cada espaço.</p>

<h2>Cada versão tem seus próprios conjuntos</h2>
<p>Os conjuntos e seus bônus não são iguais de uma versão de Dofus para outra. [[versions:sets]] têm cada um seus conjuntos, seus números de peças e seus valores de bônus, porque cada um é na prática seu próprio jogo. O Fashionista carrega os dados de conjunto certos para a versão que você escolheu, então um build Retro é avaliado com conjuntos Retro, não modernos.</p>

<h2>Alguns conjuntos tiram em vez de dar</h2>
<p>Nem todo bônus de conjunto é um bônus. Um conjunto, a Maldição de Cire Momore, <strong>limita</strong> um atributo em vez de aumentá-lo, e o teto cai quanto mais peças você usa. No Dofus 3 e no beta, com duas peças você fica em 4 PM, 4 de alcance e 4 invocações, e com as seis cai para <strong>2 PM</strong>, abaixo dos 3 com que você começa o jogo. Em troca, ela entrega potência, iniciativa e resistências enormes. É uma troca proposital, não um bug, e é por isso que às vezes você encontra um personagem muito equipado se arrastando pelo mapa. Retro e Touch não têm nenhum conjunto assim: a Maldição está no Dofus 3, no beta e no Dofus 2, e o Dofus 2 tem os próprios tetos. O otimizador aplica o limite, então se você travar essas peças vai ver os PM reduzidos no seu resultado, e não um número que o jogo nunca daria.</p>

<h2>Deixe a ferramenta fazer a conta dos conjuntos</h2>
<p>Você quase nunca precisa planejar os conjuntos na mão. O otimizador já conhece cada bônus de conjunto e o compara com misturar itens avulsos: se usar quatro peças de um conjunto ganha de quatro melhores itens separados para os seus objetivos, ele escolhe o conjunto; se não, mistura. Ajuste suas prioridades de atributos, rode e veja o resultado. Quer ver a diferença que um conjunto faz? Monte uma versão e use o <a href="/choose_compare_sets/">comparador</a> para colocar um build cheio de conjunto ao lado de um misto e ver exatamente o que cada atributo custa.</p>

<p><em>Curioso sobre quais conjuntos combinam com seus objetivos? <a href="/setup/">Monte aqui.</a></em></p>
''',
            },
            'de': {
                'title': 'Set-Boni: wie Sets deinen Build stärker machen',
                'desc': "Trage mehrere Items eines Sets und du schaltest Boni frei, die mit jedem Teil wachsen. Wie Set-Boni funktionieren und wann sich ein volles Set lohnt.",
                'lead': "Trage mehrere Items eines Sets und du schaltest Boni frei, die mit jedem Teil wachsen. Wie sie funktionieren, und wann ein volles Set das Mischen schlägt.",
                'body': '''
<h2>Was ein Set-Bonus wirklich ist</h2>
<p>Ein Set ist eine Gruppe von Items, die zum gemeinsamen Tragen gedacht sind. Lege zwei oder mehr Teile desselben Sets an, und das Spiel gibt dir <strong>Bonuswerte zusätzlich zu den Items selbst</strong>. Diese Boni sind geschenkter Wert: du bekommst sie einfach dafür, dass du Teile trägst, die deine Plätze ohnehin belegen. Deshalb sind Sets das Rückgrat der meisten Builds.</p>

<h2>Mehr Teile, größerer Bonus, weniger Freiheit</h2>
<p>Der Set-Bonus wächst mit der Zahl der getragenen Teile: zwei Items geben einen kleinen Bonus, und er steigt bei drei, vier, fünf und mehr, oft mit einem großen Sprung beim letzten Teil oder den letzten beiden. Der Haken ist der Kompromiss. Jeder Platz, den du einem Set widmest, ist ein Platz, den du nicht mit einem besseren Einzelitem füllen kannst. Ein volles Set kann grandios sein oder dir schwache Teile aufzwingen, nur um die oberste Stufe zu erreichen. Der Sweet Spot ist oft ein <strong>Teil-Set</strong>: genug Teile für einen spürbaren Bonus, der Rest deiner Plätze frei für das beste Item pro Slot.</p>

<h2>Jede Version hat ihre eigenen Sets</h2>
<p>Sets und ihre Boni sind nicht über die Dofus-Versionen hinweg gleich. [[versions:sets]] haben jeweils eigene Sets, eigene Teilezahlen und eigene Bonuswerte, weil jede praktisch ihr eigenes Spiel ist. Der Fashionista lädt die richtigen Set-Daten für die Version, die du gewählt hast, sodass ein Retro-Build an Retro-Sets gemessen wird, nicht an modernen.</p>

<h2>Manche Sets nehmen, statt zu geben</h2>
<p>Nicht jeder Set-Bonus ist ein Bonus. Ein Set, der Fluch von Cire Momore, <strong>deckelt</strong> einen Wert, statt ihn zu erhöhen, und die Grenze sinkt mit jedem weiteren Teil. In Dofus 3 und der Beta bleibst du mit zwei Teilen bei 4 BP, 4 Reichweite und 4 Beschwörungen, mit allen sechs fällst du auf <strong>2 BP</strong>, unter die 3, mit denen du ins Spiel startest. Dafür bekommst du enorme Schlagkraft, Initiative und Resistenzen. Das ist ein bewusster Tausch, kein Fehler, und deshalb siehst du manchmal einen top ausgerüsteten Charakter über die Karte kriechen. Retro und Touch haben kein solches Set: der Fluch steckt in Dofus 3, in der Beta und in Dofus 2, und Dofus 2 hat eigene Grenzen. Der Optimierer hält sich an die Grenze, wenn du diese Teile also festsetzt, siehst du die reduzierten BP in deinem Ergebnis statt einer Zahl, die das Spiel dir nie geben würde.</p>

<h2>Lass das Tool die Set-Rechnung machen</h2>
<p>Du musst Sets fast nie von Hand planen. Der Optimierer kennt jeden Set-Bonus bereits und wägt ihn gegen das Mischen einzelner Items ab: wenn vier Teile eines Sets für deine Ziele vier separate Top-Items schlagen, wählt er das Set; wenn nicht, mischt er. Stelle deine Wert-Prioritäten ein, lass ihn laufen und schau dir das Ergebnis an. Willst du den Unterschied sehen, den ein Set macht? Bau eine Version und stelle mit dem <a href="/choose_compare_sets/">Vergleicher</a> einen Set-lastigen Build neben einen gemischten, um genau zu sehen, was jeder Wert kostet.</p>

<p><em>Neugierig, welche Sets zu deinen Zielen passen? <a href="/setup/">Bau es hier.</a></em></p>
''',
            },
        },
    },

    # ------------------------------------------------------------------ #
    'ap-mp-range-caps': {
        'published': '2026-07-22',
        'i18n': {
            'en': {
                'title': 'AP, MP and range: the caps that shape every build',
                'desc': "Modern Dofus caps you at 12 AP, 6 MP and 6 range, but Retro doesn't. What the limits are, why exos count once, and how to build around them.",
                'lead': "Modern Dofus hard-caps your AP, MP and range; Dofus Retro doesn't. Here's what the limits actually are, and how to build around them.",
                'body': '''
<h2>Why these three stats rule everything</h2>
<p>AP (action points), MP (movement points) and range decide what your character can physically do on a turn. One more AP is often a whole extra spell; one more MP is the difference between reaching the enemy and eating a wasted turn; range lets you hit before you get hit. That's why every build fights over them, and why gear that gives them is expensive.</p>

<h2>The modern caps: 12 AP, 6 MP, 6 range</h2>
<p>In modern Dofus (Dofus 3, the beta, Dofus 2 and Touch) a character is hard-capped at <strong>12 AP, 6 MP and 6 range</strong>, no matter how much gear you pile on. Anything above that simply is not counted: the item still equips, the extra points just do nothing. Ankama added this "PA/PM/PO limitation" back in Dofus 2 to stop stat inflation, and every modern version inherited it. You start with 3 MP and 6 AP, 7 from level 100, so in practice you are shopping for +5 or +6 AP, +3 MP and up to +6 range from your equipment.</p>

<h2>Exotic bonuses only count once</h2>
<p>Overmaging an item with an "exotic" AP, MP or range bonus (one the item never had) is powerful, but the game counts only <strong>one</strong> exo AP, one exo MP and one exo range across your whole set. You can put a +1 AP exo on three different items; only one of them counts. Plan around a single exo per stat, not a stack.</p>

<h2>Retro plays by the old rules</h2>
<p>Dofus Retro (1.29) never got the limitation, so there is <strong>no 12/6/6 ceiling</strong> there. Exotic AP and MP stack for real, which is exactly why iconic Retro builds reach 17 AP or 7 MP. Each forgeable piece takes one exo (AP, MP or range), and the Fashionista lets you say how many pieces carry each one. If you are theorycrafting on Retro, do not assume the modern caps: the Fashionista lets you require more than 12 AP on a Retro build precisely because the game does.</p>

<h2>Putting it to work in the tool</h2>
<p>Because these stats are capped and scarce, you usually <strong>lock them to a target</strong> instead of weighting them: set a minimum of, say, 11 AP and 6 MP, then let the optimizer spend everything else on damage or resistance. Decide the breakpoints your spell combo needs, lock them, and you will never waste gear overshooting a number the game would ignore anyway.</p>

<p><em>Know your caps? <a href="/setup/">Build around them here.</a></em></p>
''',
            },
            'fr': {
                'title': 'PA, PM et portée : les plafonds qui façonnent chaque build',
                'desc': "Le Dofus moderne te plafonne à 12 PA, 6 PM et 6 de portée, pas le Retro. Les limites réelles, pourquoi les exos comptent une fois, et comment faire avec.",
                'lead': "Le Dofus moderne plafonne dur tes PA, PM et portée ; le Retro non. Voilà ce que valent vraiment les limites, et comment construire autour.",
                'body': '''
<h2>Pourquoi ces trois stats commandent tout</h2>
<p>Les PA (points d'action), les PM (points de mouvement) et la portée décident de ce que ton perso peut physiquement faire dans un tour. Un PA de plus, c'est souvent un sort entier en rab ; un PM de plus, c'est atteindre l'ennemi au lieu de perdre ton tour ; la portée te laisse taper avant de te faire taper. C'est pour ça que tous les builds se les arrachent, et que le stuff qui en donne coûte cher.</p>

<h2>Les plafonds modernes : 12 PA, 6 PM, 6 de portée</h2>
<p>Sur le Dofus moderne (Dofus 3, la bêta, Dofus 2 et Touch), un personnage est plafonné dur à <strong>12 PA, 6 PM et 6 de portée</strong>, peu importe la montagne de stuff que tu empiles. Tout ce qui dépasse n'est tout simplement pas compté : l'objet s'équipe quand même, les points en trop ne servent à rien. Ankama a ajouté cette "limitation PA/PM/PO" dès Dofus 2 pour stopper l'inflation des stats, et toutes les versions modernes en ont hérité. Tu démarres avec 3 PM et 6 PA, 7 à partir du niveau 100, donc en vrai tu cherches +5 ou +6 PA, +3 PM et jusqu'à +6 de portée sur ton équipement.</p>

<h2>Les bonus exotiques ne comptent qu'une fois</h2>
<p>Sur-forger un objet avec un bonus "exotique" de PA, PM ou portée (un bonus que l'objet n'avait pas à l'origine), c'est puissant, mais le jeu ne compte qu'<strong>un seul</strong> PA exo, un seul PM exo et une seule portée exo sur tout ton équipement. Tu peux mettre un exo +1 PA sur trois objets différents ; un seul comptera. Prévois un exo unique par stat, pas une pile.</p>

<h2>Le Retro joue avec les vieilles règles</h2>
<p>Dofus Retro (1.29) n'a jamais eu la limitation, donc là il n'y a <strong>aucun plafond 12/6/6</strong>. Les PA et PM exotiques s'empilent pour de vrai, et c'est exactement pour ça que les builds Retro cultes montent à 17 PA ou 7 PM. Chaque objet forgemageable peut porter un exo (PA, PM ou portée), et Dofus Fashionista te laisse indiquer combien d'objets portent chacun. Si tu theorycraftes sur Retro, oublie les plafonds modernes : Dofus Fashionista te laisse exiger plus de 12 PA sur un build Retro, justement parce que le jeu le permet.</p>

<h2>S'en servir dans l'outil</h2>
<p>Comme ces stats sont plafonnées et rares, tu les <strong>verrouilles à un objectif</strong> plutôt que de les pondérer : mets un minimum de, disons, 11 PA et 6 PM, puis laisse l'optimiseur dépenser tout le reste en dégâts ou en résistance. Décide les paliers dont ton combo de sorts a besoin, verrouille-les, et tu ne gaspilleras jamais de stuff à dépasser un nombre que le jeu ignorerait de toute façon.</p>

<p><em>Tu connais tes plafonds ? <a href="/setup/">Construis autour ici.</a></em></p>
''',
            },
            'es': {
                'title': 'PA, PM y alcance: los topes que moldean cada build',
                'desc': "El Dofus moderno te limita a 12 PA, 6 PM y 6 de alcance, el Retro no. Qué valen los límites, por qué los exo cuentan una vez, y cómo construir con eso.",
                'lead': "El Dofus moderno limita a fondo tus PA, PM y alcance; el Dofus Retro no. Esto es lo que valen de verdad los límites, y cómo construir con ellos.",
                'body': '''
<h2>Por qué estas tres características mandan sobre todo</h2>
<p>Los PA (puntos de acción), los PM (puntos de movimiento) y el alcance deciden lo que tu personaje puede hacer físicamente en un turno. Un PA más suele ser un hechizo entero extra; un PM más es llegar al enemigo en vez de perder el turno; el alcance te deja pegar antes de que te peguen. Por eso todos los builds se pelean por ellos, y el equipo que los da cuesta caro.</p>

<h2>Los topes modernos: 12 PA, 6 PM, 6 de alcance</h2>
<p>En el Dofus moderno (Dofus 3, la beta, Dofus 2 y Touch) un personaje está limitado a <strong>12 PA, 6 PM y 6 de alcance</strong>, por mucho equipo que amontones. Todo lo que pase de ahí simplemente no se cuenta: el objeto se equipa igual, los puntos de más no hacen nada. Ankama añadió esta "limitación PA/PM/PO" ya en Dofus 2 para frenar la inflación de características, y todas las versiones modernas la heredaron. Empiezas con 3 PM y 6 PA, 7 a partir del nivel 100, así que en realidad buscas +5 o +6 PA, +3 PM y hasta +6 de alcance en tu equipo.</p>

<h2>Los bonus exóticos cuentan solo una vez</h2>
<p>Sobreforjar un objeto con un bonus "exótico" de PA, PM o alcance (uno que el objeto no tenía de origen) es potente, pero el juego cuenta solo <strong>un</strong> PA exótico, un PM exótico y un alcance exótico en todo tu equipo. Puedes poner un exo de +1 PA en tres objetos distintos; solo contará uno. Planifica un único exo por característica, no una pila.</p>

<h2>El Retro juega con las reglas viejas</h2>
<p>Dofus Retro (1.29) nunca tuvo la limitación, así que ahí no hay <strong>ningún tope 12/6/6</strong>. Los PA y PM exóticos se acumulan de verdad, y por eso los builds Retro míticos llegan a 17 PA o 7 PM. Cada objeto forjamagueable admite un exo (PA, PM o alcance), y Dofus Fashionista te deja indicar cuántos objetos llevan cada uno. Si haces theorycraft en Retro, olvida los topes modernos: Dofus Fashionista te deja exigir más de 12 PA en un build Retro, precisamente porque el juego lo permite.</p>

<h2>Aprovecharlo en la herramienta</h2>
<p>Como estas características están limitadas y son escasas, normalmente las <strong>bloqueas a un objetivo</strong> en vez de ponderarlas: pon un mínimo de, digamos, 11 PA y 6 PM, y deja que el optimizador gaste todo lo demás en daño o resistencia. Decide los umbrales que tu combo de hechizos necesita, bloquéalos, y nunca malgastarás equipo pasándote de un número que el juego ignoraría igualmente.</p>

<p><em>¿Conoces tus topes? <a href="/setup/">Construye en torno a ellos aquí.</a></em></p>
''',
            },
            'pt': {
                'title': 'PA, PM e alcance: os limites que moldam cada build',
                'desc': "O Dofus moderno te limita a 12 PA, 6 PM e 6 de alcance, mas o Retro não. O que valem os limites, por que os exo contam uma vez, e como construir com isso.",
                'lead': "O Dofus moderno limita a fundo seus PA, PM e alcance; o Dofus Retro não. Aqui está o que os limites valem de verdade, e como construir em torno deles.",
                'body': '''
<h2>Por que essas três estatísticas mandam em tudo</h2>
<p>Os PA (pontos de ação), os PM (pontos de movimento) e o alcance decidem o que seu personagem consegue fazer fisicamente num turno. Um PA a mais costuma ser um feitiço inteiro extra; um PM a mais é alcançar o inimigo em vez de perder o turno; o alcance deixa você bater antes de apanhar. É por isso que todo build briga por eles, e o equipamento que os dá custa caro.</p>

<h2>Os limites modernos: 12 PA, 6 PM, 6 de alcance</h2>
<p>No Dofus moderno (Dofus 3, o beta, Dofus 2 e Touch) um personagem é limitado a <strong>12 PA, 6 PM e 6 de alcance</strong>, não importa quanto equipamento você empilhe. Tudo acima disso simplesmente não é contado: o item ainda equipa, os pontos a mais não fazem nada. A Ankama adicionou essa "limitação PA/PM/PO" já no Dofus 2 para frear a inflação de estatísticas, e todas as versões modernas herdaram. Você começa com 3 PM e 6 PA, 7 a partir do nível 100, então na prática você procura +5 ou +6 PA, +3 PM e até +6 de alcance no seu equipamento.</p>

<h2>Os bônus exóticos contam só uma vez</h2>
<p>Sobreforjar um item com um bônus "exótico" de PA, PM ou alcance (um que o item não tinha de origem) é forte, mas o jogo conta só <strong>um</strong> PA exótico, um PM exótico e um alcance exótico em todo o seu equipamento. Você pode colocar um exo de +1 PA em três itens diferentes; só um vai contar. Planeje um único exo por estatística, não uma pilha.</p>

<h2>O Retro joga com as regras antigas</h2>
<p>Dofus Retro (1.29) nunca teve a limitação, então ali não existe <strong>nenhum limite 12/6/6</strong>. Os PA e PM exóticos se acumulam de verdade, e é exatamente por isso que os builds Retro clássicos chegam a 17 PA ou 7 PM. Cada item forjamagificável recebe um exo (PA, PM ou alcance), e o Fashionista deixa você dizer quantos itens têm cada um. Se você faz theorycraft no Retro, esqueça os limites modernos: o Fashionista deixa você exigir mais de 12 PA num build Retro, justamente porque o jogo permite.</p>

<h2>Usando isso na ferramenta</h2>
<p>Como essas estatísticas são limitadas e escassas, você normalmente as <strong>trava num objetivo</strong> em vez de ponderá-las: coloque um mínimo de, digamos, 11 PA e 6 PM, e deixe o otimizador gastar todo o resto em dano ou resistência. Decida os limiares que seu combo de feitiços precisa, trave-os, e você nunca vai desperdiçar equipamento passando de um número que o jogo ignoraria de qualquer forma.</p>

<p><em>Conhece seus limites? <a href="/setup/">Construa em torno deles aqui.</a></em></p>
''',
            },
            'de': {
                'title': 'AP, BP und Reichweite: die Grenzen, die jeden Build prägen',
                'desc': "Das moderne Dofus deckelt dich bei 12 AP, 6 BP und 6 Reichweite, Retro nicht. Was die Grenzen bedeuten und wie du sinnvoll drumherum baust.",
                'lead': "Das moderne Dofus deckelt deine AP, BP und Reichweite hart; Dofus Retro nicht. Hier steht, was die Grenzen wirklich bedeuten und wie du drumherum baust.",
                'body': '''
<h2>Warum diese drei Werte über alles bestimmen</h2>
<p>AP (Aktionspunkte), BP (Bewegungspunkte) und Reichweite entscheiden, was deine Figur in einer Runde überhaupt tun kann. Ein AP mehr ist oft ein ganzer zusätzlicher Zauber; ein BP mehr heißt, den Gegner zu erreichen, statt die Runde zu verlieren; Reichweite lässt dich treffen, bevor du getroffen wirst. Deshalb kämpft jeder Build um sie, und Ausrüstung, die sie gibt, ist teuer.</p>

<h2>Die modernen Grenzen: 12 AP, 6 BP, 6 Reichweite</h2>
<p>Im modernen Dofus (Dofus 3, die Beta, Dofus 2 und Touch) ist eine Figur hart bei <strong>12 AP, 6 BP und 6 Reichweite</strong> gedeckelt, egal wie viel Ausrüstung du stapelst. Alles darüber wird schlicht nicht gezählt: der Gegenstand lässt sich trotzdem anlegen, die überschüssigen Punkte bringen nichts. Ankama hat diese Begrenzung von AP, BP und Reichweite schon in Dofus 2 eingeführt, um die Werte-Inflation zu bremsen, und jede moderne Version hat sie geerbt. Du startest mit 3 BP und 6 AP, ab Stufe 100 mit 7, suchst also in Wahrheit +5 oder +6 AP, +3 BP und bis zu +6 Reichweite auf deiner Ausrüstung.</p>

<h2>Exotische Boni zählen nur einmal</h2>
<p>Einen Gegenstand mit einem „exotischen“ AP-, BP- oder Reichweiten-Bonus zu übermagen (einen, den der Gegenstand nie hatte), ist stark, aber das Spiel zählt über deine gesamte Ausrüstung nur <strong>einen</strong> Exo-AP, einen Exo-BP und eine Exo-Reichweite. Du kannst drei verschiedenen Gegenständen einen Exo mit +1 AP geben; nur einer zählt. Plane mit einem einzigen Exo pro Wert, nicht mit einem Stapel.</p>

<h2>Retro spielt nach den alten Regeln</h2>
<p>Dofus Retro (1.29) hat die Begrenzung nie bekommen, also gibt es dort <strong>keine 12/6/6-Decke</strong>. Exotische AP und BP stapeln sich wirklich, und genau deshalb erreichen legendäre Retro-Builds 17 AP oder 7 BP. Jeder mit Schmiedmagie bearbeitete Gegenstand kann einen Exo tragen (AP, BP oder Reichweite), und der Fashionista lässt dich für jeden Exo angeben, wie viele Gegenstände ihn tragen. Wenn du auf Retro theorycraftest, vergiss die modernen Grenzen: der Fashionista lässt dich auf einem Retro-Build mehr als 12 AP verlangen, gerade weil das Spiel es erlaubt.</p>

<h2>So nutzt du das im Tool</h2>
<p>Weil diese Werte gedeckelt und knapp sind, <strong>legst du sie meist auf ein Ziel fest</strong>, statt sie zu gewichten: setze ein Minimum von etwa 11 AP und 6 BP und lass den Optimierer alles Übrige in Schaden oder Resistenz stecken. Entscheide die Schwellen, die deine Zauberkombo braucht, lege sie fest, und du verschwendest nie Ausrüstung dafür, eine Zahl zu überschreiten, die das Spiel ohnehin ignorieren würde.</p>

<p><em>Kennst du deine Grenzen? <a href="/setup/">Bau hier darum herum.</a></em></p>
''',
            },
        },
    },

    # ------------------------------------------------------------------ #
    'getting-started': {
        'published': '2026-06-30',
        'i18n': {
            'en': {
                'title': 'Your first Dofus build, step by step',
                'desc': "You picked a class, you're staring at a wall of items with no clue which belt fits. Here's how to go from nothing to a full optimized set in minutes.",
                'lead': "You picked a class, you're staring at a wall of items, and you have no clue which belt actually fits. That's exactly what the Fashionista is for.",
                'body': '''
<h2>1. Start a build</h2>
<p>Hit <a href="/setup/">Create a build</a>, pick your class, your level and the Dofus version you play. That's the whole setup. If you'd rather not fiddle with anything, two shortcuts get you a build almost instantly:</p>
<ul>
<li><a href="/quickstart/">Quick start</a>: answer three quick questions and you get a set.</li>
<li><a href="/smartbuild/">Smart build</a>: literally describe what you want in plain words ("agility Sram level 200, 11 AP, max range") and it sets things up for you.</li>
</ul>

<h2>2. Tell it what you actually want</h2>
<p>This is where most people overthink it. The wizard gives you sliders: AP, MP, range, the element you hit with, vitality, and so on. You're not entering numbers item by item, you're telling the tool how much each stat is <strong>worth to you</strong>. Want a glass cannon? Crank damage and element, leave vitality low. Playing competitive PvP? Push resistance and lock your AP/MP. You can always come back and nudge a slider later.</p>

<h2>3. Read the suggestion (and push back on it)</h2>
<p>The tool spits out a full set: weapon, armor, rings, cloak, dofus, the lot. It won't always be what you pictured, and that's fine. Three things you'll use constantly:</p>
<ul>
<li><strong>Forbid</strong> an item you can't afford or don't have, it'll find the next best thing.</li>
<li><strong>Lock</strong> an item you already own so the build is built around it.</li>
<li><strong>Tailor a new set</strong> after any change to re-run the optimization.</li>
</ul>

<h2>4. Save it, share it, compare it</h2>
<p>Make a free account to keep your builds. Every build gets a share link you can drop in your guild chat, and you can throw two or more builds into the <a href="/choose_compare_sets/">comparison</a> to see them side by side. Simple as that, you're done.</p>

<p><em>New here? The fastest way to learn is to just <a href="/quickstart/">make one build</a> and tweak it.</em></p>
''',
            },
            'fr': {
                'title': 'Ton premier stuff Dofus, étape par étape',
                'desc': "T'as choisi ta classe, une montagne d'items devant les yeux, aucune idée de quoi mettre. Passer de zéro à un stuff complet et optimisé en quelques minutes.",
                'lead': "T'as choisi ta classe, t'as une montagne d'items devant les yeux et aucune idée de quelle ceinture coller. C'est exactement à ça que sert Dofus Fashionista.",
                'body': '''
<h2>1. Crée un build</h2>
<p>Clique sur <a href="/setup/">Créer un build</a>, choisis ta classe, ton niveau et la version de Dofus que tu joues. C'est toute la config. Et si t'as la flemme de régler quoi que ce soit, deux raccourcis te sortent un stuff quasi instantanément :</p>
<ul>
<li><a href="/quickstart/">Démarrage rapide</a> : trois questions et t'as un stuff.</li>
<li><a href="/smartbuild/">Build intelligent</a> : tu décris littéralement ce que tu veux en français ("Sram agi niveau 200, 11 PA, portée max") et il te prépare tout.</li>
</ul>

<h2>2. Dis-lui vraiment ce que tu veux</h2>
<p>C'est là que la plupart des gens se prennent la tête pour rien. L'assistant te donne des curseurs : PA, PM, portée, l'élément avec lequel tu tapes, la vita, etc. Tu ne rentres pas les items un par un, tu dis à l'outil combien chaque carac <strong>vaut pour toi</strong>. Tu veux un build full dégâts ? Monte les dégâts et l'élément, laisse la vita en bas. Tu fais du PvP compétitif ? Pousse la résistance et verrouille tes PA/PM. Tu pourras toujours revenir bouger un curseur après.</p>

<h2>3. Lis la proposition (et conteste-la)</h2>
<p>L'outil te sort un stuff complet : arme, panoplie, anneaux, cape, dofus, tout. Ça ne sera pas toujours ce que t'avais en tête, et c'est normal. Trois trucs que tu vas utiliser non-stop :</p>
<ul>
<li><strong>Interdire</strong> un item que tu peux pas te payer ou que t'as pas, il te trouvera le suivant.</li>
<li><strong>Verrouiller</strong> un item que t'as déjà pour construire le build autour.</li>
<li><strong>Créer un nouvel équipement</strong> après chaque changement pour relancer l'opti.</li>
</ul>

<h2>4. Sauvegarde, partage, compare</h2>
<p>Crée un compte gratuit pour garder tes builds. Chaque build a un lien de partage que tu peux balancer dans le tchat de guilde, et tu peux mettre deux builds (ou plus) dans le <a href="/choose_compare_sets/">comparateur</a> pour les voir côte à côte. Voilà, c'est plié.</p>

<p><em>Nouveau ici ? Le plus rapide pour piger, c'est juste de <a href="/quickstart/">faire un build</a> et de le bidouiller.</em></p>
''',
            },
            'es': {
                'title': 'Tu primer build de Dofus, paso a paso',
                'desc': "Elegiste clase, tienes un muro de objetos delante y ni idea de qué cinturón encaja. Así pasas de cero a un set completo y optimizado en unos minutos.",
                'lead': "Elegiste clase, tienes un muro de objetos delante y ni idea de qué cinturón encaja de verdad. Para eso está Dofus Fashionista.",
                'body': '''
<h2>1. Crea un build</h2>
<p>Dale a <a href="/setup/">Crear un build</a>, elige tu clase, tu nivel y la versión de Dofus que juegas. Esa es toda la configuración. Y si te da pereza tocar nada, dos atajos te sacan un build casi al instante:</p>
<ul>
<li><a href="/quickstart/">Inicio rápido</a>: tres preguntas y tienes un set.</li>
<li><a href="/smartbuild/">Build inteligente</a>: describe lo que quieres con tus palabras ("Sram de agilidad nivel 200, 11 PA, alcance máximo") y te lo prepara solo.</li>
</ul>

<h2>2. Dile lo que quieres de verdad</h2>
<p>Aquí es donde la mayoría se complica sin necesidad. El asistente te da deslizadores: PA, PM, alcance, el elemento con el que pegas, vitalidad y demás. No metes los objetos uno a uno: le dices a la herramienta cuánto <strong>vale para ti</strong> cada característica. ¿Quieres un build de cristal? Sube daño y elemento, deja la vita baja. ¿Haces PvP competitivo? Sube la resistencia y bloquea tus PA/PM. Siempre puedes volver y mover un deslizador después.</p>

<h2>3. Lee la sugerencia (y llévale la contraria)</h2>
<p>La herramienta te saca un set completo: arma, objetos de set, anillos, capa, dofus, todo. No siempre será lo que imaginabas, y no pasa nada. Tres cosas que vas a usar todo el rato:</p>
<ul>
<li><strong>Prohibir</strong> un objeto que no te puedes pagar o no tienes, te buscará el siguiente mejor.</li>
<li><strong>Asegurar</strong> un objeto que ya tienes para montar el build a su alrededor.</li>
<li><strong>Confeccionar un nuevo set</strong> tras cada cambio para volver a optimizar.</li>
</ul>

<h2>4. Guárdalo, compártelo, compáralo</h2>
<p>Hazte una cuenta gratis para conservar tus builds. Cada build tiene un enlace para compartir que puedes soltar en el chat del gremio, y puedes meter dos builds (o más) en el <a href="/choose_compare_sets/">comparador</a> para verlos lado a lado. Y ya está.</p>

<p><em>¿Primera vez? Lo más rápido para entenderlo es <a href="/quickstart/">montar un build</a> y trastear con él.</em></p>
''',
            },
            'pt': {
                'title': 'Seu primeiro build de Dofus, passo a passo',
                'desc': "Você escolheu a classe, tem uma parede de itens na frente e nenhuma ideia de qual cinto usar. Veja como sair do zero a um set completo e otimizado em minutos.",
                'lead': "Você escolheu a classe, tem uma parede de itens na frente e nenhuma ideia de qual cinto encaixa de verdade. É exatamente para isso que o Fashionista serve.",
                'body': '''
<h2>1. Crie um build</h2>
<p>Clique em <a href="/setup/">Criar um build</a>, escolha sua classe, seu nível e a versão de Dofus que você joga. É toda a configuração. E se você estiver com preguiça de ajustar qualquer coisa, dois atalhos entregam um build quase na hora:</p>
<ul>
<li><a href="/quickstart/">Início rápido</a>: três perguntas e você tem um set.</li>
<li><a href="/smartbuild/">Build inteligente</a>: descreva o que você quer com suas palavras ("Sram de agilidade nível 200, 11 PA, alcance máximo") e ele monta tudo pra você.</li>
</ul>

<h2>2. Diga o que você realmente quer</h2>
<p>É aqui que a maioria complica à toa. O assistente te dá controles deslizantes: PA, PM, alcance, o elemento com que você bate, vitalidade e por aí vai. Você não coloca os itens um por um, você diz pra ferramenta quanto cada atributo <strong>vale pra você</strong>. Quer um build de vidro? Aumenta dano e elemento, deixa a vita lá embaixo. Joga PvP competitivo? Sobe a resistência e trava seus PA/PM. Dá sempre pra voltar e mexer num controle depois.</p>

<h2>3. Leia a sugestão (e discorde dela)</h2>
<p>A ferramenta solta um set completo: arma, armadura, anéis, capa, dofus, tudo. Nem sempre vai ser o que você imaginou, e tudo bem. Três coisas que você vai usar o tempo todo:</p>
<ul>
<li><strong>Proibir</strong> um item que você não pode pagar ou não tem, ela acha o próximo melhor.</li>
<li><strong>Travar</strong> um item que você já tem pra montar o build em volta dele.</li>
<li><strong>Criar um set novo</strong> depois de cada mudança pra otimizar de novo.</li>
</ul>

<h2>4. Salve, compartilhe, compare</h2>
<p>Faça uma conta grátis pra guardar seus builds. Todo build ganha um link de compartilhamento que dá pra jogar no chat da guilda, e você pode colocar dois builds (ou mais) no <a href="/choose_compare_sets/">comparador</a> pra ver lado a lado. Pronto, é isso.</p>

<p><em>Primeira vez? O jeito mais rápido de entender é <a href="/quickstart/">montar um build</a> e mexer nele.</em></p>
''',
            },
            'de': {
                'title': 'Dein erster Dofus-Build, Schritt für Schritt',
                'desc': "Klasse gewählt, eine Wand voller Items vor dir, keine Ahnung, welcher Gürtel passt. So kommst du in Minuten von null zum fertigen, optimierten Set.",
                'lead': "Klasse gewählt, eine Wand voller Items vor dir, und keine Ahnung, welcher Gürtel eigentlich passt. Genau dafür ist der Fashionista da.",
                'body': '''
<h2>1. Leg einen Build an</h2>
<p>Klick auf <a href="/setup/">Build erstellen</a>, wähl deine Klasse, deine Stufe und die Dofus-Version, die du spielst. Mehr Einrichtung gibt's nicht. Und wenn du gar nichts einstellen willst, bringen dich zwei Abkürzungen fast sofort zum Build:</p>
<ul>
<li><a href="/quickstart/">Schnellstart</a>: drei Fragen, fertig ist das Set.</li>
<li><a href="/smartbuild/">Smart Build</a>: beschreib einfach in Worten, was du willst ("Agi-Sram Stufe 200, 11 AP, maximale Reichweite") und es richtet alles für dich ein.</li>
</ul>

<h2>2. Sag ihm, was du wirklich willst</h2>
<p>Hier machen es sich die meisten unnötig kompliziert. Der Assistent gibt dir Regler: AP, BP, Reichweite, das Element, mit dem du haust, Vitalität und so weiter. Du trägst nicht Item für Item Zahlen ein, du sagst dem Tool, wie viel dir jeder Wert <strong>wert ist</strong>. Glaskanone? Schadens- und Element-Regler hoch, Vita niedrig lassen. Kompetitives PvP? Resistenz hoch und AP/BP fixieren. Du kannst jederzeit zurück und einen Regler nachjustieren.</p>

<h2>3. Lies den Vorschlag (und widersprich ihm)</h2>
<p>Das Tool wirft ein komplettes Set aus: Waffe, Rüstung, Ringe, Umhang, Dofus, alles. Es wird nicht immer das sein, was du dir vorgestellt hast, und das ist okay. Drei Sachen, die du ständig brauchst:</p>
<ul>
<li>Ein Item <strong>verbieten</strong>, das du dir nicht leisten kannst oder nicht hast, es findet das nächstbeste.</li>
<li>Ein Item <strong>sperren</strong>, das du schon besitzt, damit der Build drumherum gebaut wird.</li>
<li>Klicke nach jeder Änderung auf <strong>Stelle ein neues Set zusammen</strong>, um neu zu optimieren.</li>
</ul>

<h2>4. Speichern, teilen, vergleichen</h2>
<p>Mach dir einen kostenlosen Account, um deine Builds zu behalten. Jeder Build bekommt einen Freigabelink, den du in den Gildenchat werfen kannst, und du kannst zwei Builds (oder mehr) in den <a href="/choose_compare_sets/">Vergleich</a> packen, um sie nebeneinander zu sehen. Das war's.</p>

<p><em>Neu hier? Am schnellsten verstehst du es, wenn du einfach <a href="/quickstart/">einen Build baust</a> und daran herumschraubst.</em></p>
''',
            },
        },
    },

    # ------------------------------------------------------------------ #
    'how-it-works': {
        'published': '2026-06-30',
        'i18n': {
            'en': {
                'title': 'How the optimizer actually works',
                'desc': "Most build sites are a spreadsheet: you drag in items, they total the stats. The Fashionista works backwards, you say what you want and it finds the items.",
                'lead': "Most build sites are a fancy spreadsheet: you drag items in, they add up the stats. The Fashionista works the other way round, you say what you want, it finds the items.",
                'body': '''
<h2>In three steps</h2>
<p>There is no trick to learn. The whole tool is three moves.</p>
<ul>
<li><strong>You say what you want.</strong> Your class, your level, the stats that matter to you, and the numbers you refuse to go under: 11 AP, 6 MP, 3500 vitality, whatever the build needs.</li>
<li><strong>The solver works it out.</strong> It reads the real item data of your version of the game and finds the best combination it can while respecting every condition you set.</li>
<li><strong>You stay in charge.</strong> Lock what you already own, forbid what you will never farm, switch or remove anything you dislike, and run it again. What comes back is a starting point, not a verdict.</li>
</ul>

<h2>No magic, and nothing invented</h2>
<p>No language model chooses your gear. Your priorities become equations and constraints, a solver searches the items you have not excluded, and every number it uses comes from the game's own data. The Fashionista has worked this way since February 2012, back when it was a program you installed, which is a good while before "generated" started meaning what it means today.</p>

<h2>It's an optimization problem, not a list</h2>
<p>When you set your sliders, you're handing the tool a <strong>score</strong> for every stat. It then looks for the highest-scoring set that still obeys the hard rules of the game. That's a genuine mathematical optimization, the same family of math used for scheduling planes or packing trucks, just pointed at your Iop instead.</p>
<p>The size of that question is worth a moment. A character has sixteen slots to fill. On Dofus 3 the catalogue offers well over a hundred candidates for every single one of them, and those sixteen slots can be filled in <strong>more than 10 to the power of 37</strong> different ways, a 1 followed by thirty-seven zeros. Touch and Dofus 2 are a little narrower, past 10 to the power of 36; Retro, whose catalogue is smaller, still passes 10 to the power of 28. Nothing could try those one at a time, and this doesn't try: it works out which set wins without visiting them, the way you can prove the shortest route across a city without walking every street.</p>
<p>A Standard search lasts up to 90 seconds. If nobody is waiting, it may run for up to 60 more seconds. High and Max give it longer. Most builds are settled well inside that; a tangled one comes back with the best set found in the time rather than a proof, which is why the wording here is always <em>the best it can find</em>.</p>

<h2>Why weighting beats raw stats</h2>
<p>Say intelligence is worth 1 point to you and vitality 0.2. An item with +40 int and +100 vita scores 40 + 20 = 60. An item with +60 int and +30 vita scores 60 + 6 = 66, so it wins, even though it has less vita. Multiply that across sixteen slots, set bonuses and dofus, and you get combinations no human bothers to check by hand. That's the whole point: you set the priorities, it does the boring part.</p>

<h2>The rules it never breaks</h2>
<p>Optimizing freely would be easy; optimizing <em>legally</em> is the hard bit. The solver keeps your build inside the lines:</p>
<ul>
<li>AP, MP and range targets you locked.</li>
<li>One item per slot, two different rings, real set bonuses.</li>
<li>Minimum stats you demanded (say "at least 3000 HP").</li>
<li>Items you forbade or locked, and conditions like level or class restrictions.</li>
</ul>

<h2>Every piece is yours to overrule</h2>
<p>A solution is not handed down. On any item in it you can:</p>
<ul>
<li><strong>Lock</strong> it, so the next run has to keep it.</li>
<li><strong>Forbid</strong> it, so the next run has to manage without it.</li>
<li><strong>Switch</strong> it for another item of the same kind.</li>
<li><strong>Remove</strong> it, or lock a slot empty so that nothing fills it.</li>
<li>Correct its rolls, when the one you own is not the one listed.</li>
<li>Send it to the smithmagic workbench to plan what you would rune onto it.</li>
</ul>
<p>Then run it again. That back and forth is the tool: you say what you did not like, it works around it.</p>

<h2>Why the result sometimes surprises you</h2>
<p>If the suggestion looks weird, it's usually telling you something: your weights are pulling against each other, or there simply isn't gear that hits everything at once. Drop a slider, raise another, forbid that one item you'll never farm, and re-run. After a couple of passes you'll have a set that's genuinely tuned to you, not a copy-paste meta build everyone else is wearing.</p>

<p><em>Want to see it happen? <a href="/setup/">Start a build</a> and watch it solve.</em></p>
''',
            },
            'fr': {
                'title': "Comment l'optimiseur fonctionne vraiment",
                'desc': "La plupart des sites de build sont un tableur : tu glisses, ça additionne. Dofus Fashionista fait l'inverse : dis ce que tu veux, le site trouve les items.",
                'lead': "La plupart des sites de build, c'est un tableur déguisé : tu glisses des items, ça additionne les stats. Dofus Fashionista fait l'inverse, tu dis ce que tu veux, le site trouve les items.",
                'body': '''
<h2>En trois étapes</h2>
<p>Il n'y a pas d'astuce à connaître. Tout l'outil tient en trois gestes.</p>
<ul>
<li><strong>Tu dis ce que tu veux.</strong> Ta classe, ton niveau, les stats qui comptent pour toi, et les seuils sous lesquels tu refuses de descendre : 11 PA, 6 PM, 3500 vita, ce dont ton build a besoin.</li>
<li><strong>Le solveur cherche.</strong> Il lit les données réelles des objets de ta version du jeu et trouve la meilleure combinaison qu'il puisse, en respectant chacune de tes conditions.</li>
<li><strong>Tu gardes la main.</strong> Verrouille ce que tu possèdes déjà, interdis ce que tu ne farmeras jamais, échange ou retire ce qui ne te plaît pas, et relance. Ce qui sort est un point de départ, pas un verdict.</li>
</ul>

<h2>Pas de magie, et rien d'inventé</h2>
<p>Aucun modèle de langage ne choisit ton stuff. Tes priorités deviennent des équations et des contraintes, un solveur cherche parmi les objets que tu n'as pas exclus, et chaque nombre qu'il utilise vient des données du jeu. Dofus Fashionista marche comme ça depuis février 2012, à l'époque où c'était encore un logiciel à installer, soit un bon moment avant que le mot «&nbsp;généré&nbsp;» ne veuille dire ce qu'il veut dire aujourd'hui.</p>

<h2>C'est un problème d'optimisation, pas une liste</h2>
<p>Quand tu règles tes curseurs, tu donnes en fait un <strong>score</strong> à chaque carac. Il cherche ensuite le stuff au plus gros score total qui respecte quand même les règles dures du jeu. C'est de la vraie optimisation mathématique, la même famille de maths qui sert à planifier des avions ou à remplir des camions, juste braquée sur ton Iop.</p>
<p>La taille de la question mérite qu'on s'y arrête. Un personnage a seize emplacements à remplir. Sur Dofus 3, le catalogue propose bien plus d'une centaine de candidats pour chacun d'eux, et ces seize emplacements peuvent être remplis de <strong>plus de 10 puissance 37</strong> façons différentes, un 1 suivi de trente-sept zéros. Touch et Dofus 2 sont un peu plus étroits, au-delà de 10 puissance 36 ; Retro, dont le catalogue est plus petit, dépasse encore 10 puissance 28. Rien ne pourrait les essayer une par une, et lui n'essaie pas : il détermine quel stuff gagne sans les visiter, comme on peut prouver le plus court chemin dans une ville sans parcourir chaque rue.</p>
<p>Une recherche Standard dure jusqu'à 90 secondes. Si personne n'attend, elle peut continuer jusqu'à 60 secondes de plus. Élevée et Max lui donnent plus de temps. La plupart des builds sont réglés bien avant ; un build emmêlé rend le meilleur stuff trouvé dans le temps imparti plutôt qu'une preuve, et c'est pour ça que la formulation ici est toujours <em>la meilleure qu'il puisse trouver</em>.</p>

<h2>Pourquoi pondérer bat les stats brutes</h2>
<p>Mettons que l'intelligence vaut 1 point pour toi et la vita 0,2. Un item +40 intel et +100 vita marque 40 + 20 = 60. Un item +60 intel et +30 vita marque 60 + 6 = 66, donc il gagne, alors qu'il a moins de vita. Multiplie ça sur seize emplacements, les bonus de panoplie et les dofus, et tu obtiens des combinaisons que personne ne s'amuse à vérifier à la main. C'est tout l'intérêt : tu poses les priorités, lui fait la partie chiante.</p>

<h2>Les règles qu'il ne casse jamais</h2>
<p>Optimiser librement, c'est facile ; optimiser <em>légalement</em>, c'est le vrai boulot. Le solveur garde ton build dans les clous :</p>
<ul>
<li>Les objectifs de PA, PM et portée que t'as verrouillés.</li>
<li>Un item par emplacement, deux anneaux différents, les vrais bonus de panoplie.</li>
<li>Les stats minimales que t'as exigées (genre "au moins 3000 PV").</li>
<li>Les items interdits ou verrouillés, et les conditions type niveau ou restriction de classe.</li>
</ul>

<h2>Chaque pièce reste la tienne</h2>
<p>Une solution ne tombe pas d'en haut. Sur n'importe quel objet, tu peux :</p>
<ul>
<li>Le <strong>verrouiller</strong>, pour que la prochaine passe le garde.</li>
<li>L'<strong>interdire</strong>, pour que la prochaine passe fasse sans.</li>
<li>L'<strong>échanger</strong> contre un autre objet du même type.</li>
<li>Le <strong>retirer</strong>, ou verrouiller l'emplacement vide pour que rien ne vienne le remplir.</li>
<li>Corriger ses jets, quand celui que tu possèdes n'est pas celui listé.</li>
<li>L'envoyer à l'atelier de forgemagie pour préparer ce que tu lui mettrais.</li>
</ul>
<p>Puis relance. C'est cet aller-retour, l'outil : tu dis ce qui ne t'a pas plu, il fait avec.</p>

<h2>Pourquoi le résultat te surprend parfois</h2>
<p>Si la proposition a l'air bizarre, en général elle te dit quelque chose : tes poids se tirent dessus, ou il n'existe tout simplement pas de stuff qui coche tout d'un coup. Baisse un curseur, monte un autre, interdis cet item que tu farmeras jamais, et relance. Au bout de deux-trois passes, t'as un stuff vraiment réglé pour toi, pas un build meta copié-collé que tout le monde porte.</p>

<p><em>Envie de voir ça en vrai ? <a href="/setup/">Lance un build</a> et regarde-le résoudre.</em></p>
''',
            },
            'es': {
                'title': 'Cómo funciona de verdad el optimizador',
                'desc': "La mayoría de las webs de builds son una hoja de cálculo: arrastras objetos y suman. Dofus Fashionista hace lo contrario: di qué quieres y los encuentra.",
                'lead': "La mayoría de las webs de builds son una hoja de cálculo con maquillaje: arrastras objetos y suman las características. Dofus Fashionista hace lo contrario, tú dices qué quieres y el sitio encuentra los objetos.",
                'body': '''
<h2>En tres pasos</h2>
<p>No hay truco que aprender. Toda la herramienta cabe en tres gestos.</p>
<ul>
<li><strong>Tú dices lo que quieres.</strong> Tu clase, tu nivel, las características que te importan y los mínimos por debajo de los que no piensas bajar: 11 PA, 6 PM, 3500 de vitalidad, lo que pida tu build.</li>
<li><strong>El solver lo resuelve.</strong> Lee los datos reales de los objetos de tu versión del juego y encuentra la mejor combinación que puede, respetando cada una de tus condiciones.</li>
<li><strong>Tú mandas.</strong> Asegura lo que ya tienes, prohíbe lo que no vas a farmear nunca, cambia o quita lo que no te guste, y vuelve a lanzar. Lo que sale es un punto de partida, no un veredicto.</li>
</ul>

<h2>Nada de magia, y nada inventado</h2>
<p>Ningún modelo de lenguaje elige tu equipo. Tus prioridades se convierten en ecuaciones y restricciones, un solver recorre los objetos que no hayas excluido, y cada número que usa sale de los datos del propio juego. Dofus Fashionista funciona así desde febrero de 2012, cuando todavía era un programa que instalabas, bastante antes de que la palabra «generado» significara lo que significa hoy.</p>

<h2>Es un problema de optimización, no una lista</h2>
<p>Cuando ajustas los deslizadores, en realidad le das una <strong>puntuación</strong> a cada característica. Luego busca el set con la puntuación más alta que siga respetando las reglas duras del juego. Es optimización matemática de verdad, la misma familia de mates que sirve para planificar aviones o llenar camiones, solo que apuntando a tu Yopuka.</p>
<p>Vale la pena detenerse en el tamaño de la pregunta. Un personaje tiene dieciséis ranuras que llenar. En Dofus 3 el catálogo ofrece bastante más de cien candidatos para cada una, y esas dieciséis ranuras se pueden llenar de <strong>más de 10 elevado a 37</strong> maneras distintas, un 1 seguido de treinta y siete ceros. Touch y Dofus 2 son algo más estrechos, por encima de 10 elevado a 36; Retro, con un catálogo más pequeño, todavía supera 10 elevado a 28. Nada podría probarlas una a una, y esto no lo intenta: averigua qué set gana sin visitarlas, igual que se puede demostrar el camino más corto por una ciudad sin recorrer cada calle.</p>
<p>Una búsqueda Estándar dura hasta 90 segundos. Si nadie espera, puede seguir hasta 60 segundos más. Alta y Máx le dan más tiempo. La mayoría de los builds se resuelven mucho antes; uno enredado devuelve el mejor set encontrado en ese tiempo en vez de una demostración, y por eso aquí siempre se dice <em>la mejor que sea capaz de encontrar</em>.</p>

<h2>Por qué ponderar gana a las características en bruto</h2>
<p>Pongamos que la inteligencia vale 1 punto para ti y la vitalidad 0,2. Un objeto con +40 inteligencia y +100 vita puntúa 40 + 20 = 60. Uno con +60 inteligencia y +30 vita puntúa 60 + 6 = 66, así que gana, aunque tenga menos vita. Multiplica eso por dieciséis ranuras, bonus de set y dofus, y salen combinaciones que nadie se pone a comprobar a mano. Esa es la gracia: tú pones las prioridades, el sitio hace lo aburrido.</p>

<h2>Las reglas que nunca rompe</h2>
<p>Optimizar libremente es fácil; optimizar <em>de forma legal</em> es lo difícil. El solver mantiene tu build dentro de las líneas:</p>
<ul>
<li>Los objetivos de PA, PM y alcance que bloqueaste.</li>
<li>Un objeto por ranura, dos anillos distintos, bonus de set reales.</li>
<li>Las características mínimas que exigiste (por ejemplo "al menos 3000 PdV").</li>
<li>Los objetos que prohibiste o aseguraste, y condiciones como nivel o restricción de clase.</li>
</ul>

<h2>Cada pieza sigue siendo tuya</h2>
<p>Una solución no cae desde arriba. Sobre cualquier objeto puedes:</p>
<ul>
<li><strong>Asegurarlo</strong>, para que la siguiente pasada lo conserve.</li>
<li><strong>Prohibirlo</strong>, para que la siguiente pasada se apañe sin él.</li>
<li><strong>Cambiarlo</strong> por otro objeto del mismo tipo.</li>
<li><strong>Quitarlo</strong>, o asegurar la ranura vacía para que nada la ocupe.</li>
<li>Corregir sus tiradas, cuando el que tienes no es el que aparece listado.</li>
<li>Mandarlo al taller de forjamagia para planear lo que le pondrías.</li>
</ul>
<p>Y vuelve a lanzar. Ese ida y vuelta es la herramienta: dices lo que no te gustó y ella se las arregla con eso.</p>

<h2>Por qué el resultado a veces sorprende</h2>
<p>Si la sugerencia parece rara, normalmente te está diciendo algo: tus pesos tiran unos contra otros, o simplemente no existe equipo que lo cumpla todo a la vez. Baja un deslizador, sube otro, prohíbe ese objeto que no vas a farmear nunca, y vuelve a lanzar. Tras un par de pasadas tendrás un set afinado para ti de verdad, no un build meta copiado que lleva todo el mundo.</p>

<p><em>¿Quieres verlo en acción? <a href="/setup/">Empieza un build</a> y míralo resolver.</em></p>
''',
            },
            'pt': {
                'title': 'Como o otimizador funciona de verdade',
                'desc': "A maioria dos sites de build é uma planilha: você arrasta itens e ela soma. O Fashionista faz o contrário, você diz o que quer e ele acha os itens.",
                'lead': "A maioria dos sites de build é uma planilha disfarçada: você arrasta itens e ela soma os atributos. O Fashionista faz o contrário, você diz o que quer e ele acha os itens.",
                'body': '''
<h2>Em três passos</h2>
<p>Não tem truque pra aprender. A ferramenta inteira cabe em três gestos.</p>
<ul>
<li><strong>Você diz o que quer.</strong> Sua classe, seu nível, os atributos que importam pra você e os mínimos abaixo dos quais você não desce: 11 PA, 6 PM, 3500 de vitalidade, o que o build precisar.</li>
<li><strong>O solver resolve.</strong> Ele lê os dados reais dos itens da sua versão do jogo e acha a melhor combinação que consegue, respeitando cada uma das suas condições.</li>
<li><strong>Você continua no comando.</strong> Trave o que você já tem, proíba o que nunca vai farmar, troque ou tire o que não gostar, e rode de novo. O que sai é um ponto de partida, não um veredito.</li>
</ul>

<h2>Nada de magia, e nada inventado</h2>
<p>Nenhum modelo de linguagem escolhe o seu equipamento. Suas prioridades viram equações e restrições, um solver procura entre os itens que você não excluiu, e cada número que ele usa vem dos dados do próprio jogo. O Fashionista funciona assim desde fevereiro de 2012, quando ainda era um programa que você instalava, bem antes de a palavra "gerado" significar o que significa hoje.</p>

<h2>É um problema de otimização, não uma lista</h2>
<p>Quando você ajusta os controles, na real você dá uma <strong>pontuação</strong> pra cada atributo. Depois ela procura o conjunto de maior pontuação que ainda respeita as regras duras do jogo. É otimização matemática de verdade, a mesma família de matemática que serve pra planejar voos ou encher caminhões, só que apontada pro seu Iop.</p>
<p>Vale parar um instante no tamanho da pergunta. Um personagem tem dezesseis slots pra preencher. No Dofus 3 o catálogo oferece bem mais de cem candidatos pra cada um, e esses dezesseis slots podem ser preenchidos de <strong>mais de 10 elevado a 37</strong> maneiras diferentes, um 1 seguido de trinta e sete zeros. Touch e Dofus 2 são um pouco mais estreitos, acima de 10 elevado a 36; o Retro, com um catálogo menor, ainda passa de 10 elevado a 28. Nada conseguiria testar isso um por um, e ela nem tenta: descobre qual conjunto vence sem visitar todos, do mesmo jeito que dá pra provar o caminho mais curto por uma cidade sem andar por cada rua.</p>
<p>Uma busca Padrão dura até 90 segundos. Se ninguém estiver esperando, ela pode continuar por até mais 60 segundos. Alta e Máx dão mais tempo. A maioria dos builds se resolve bem antes; um build embolado devolve o melhor conjunto achado nesse tempo em vez de uma prova, e por isso aqui se diz sempre <em>a melhor que ela conseguir encontrar</em>.</p>

<h2>Por que ponderar ganha dos atributos crus</h2>
<p>Digamos que inteligência vale 1 ponto pra você e vitalidade 0,2. Um item com +40 inteligência e +100 vita pontua 40 + 20 = 60. Um com +60 inteligência e +30 vita pontua 60 + 6 = 66, então ganha, mesmo tendo menos vita. Multiplica isso por dezesseis slots, bônus de conjunto e dofus, e saem combinações que ninguém fica conferindo na mão. É essa a sacada: você define as prioridades, ela faz a parte chata.</p>

<h2>As regras que ela nunca quebra</h2>
<p>Otimizar livremente é fácil; otimizar <em>de forma válida</em> é a parte difícil. O solver mantém seu build dentro das linhas:</p>
<ul>
<li>As metas de PA, PM e alcance que você travou.</li>
<li>Um item por slot, dois anéis diferentes, bônus de conjunto reais.</li>
<li>Os atributos mínimos que você exigiu (tipo "pelo menos 3000 PV").</li>
<li>Os itens que você proibiu ou travou, e condições como nível ou restrição de classe.</li>
</ul>

<h2>Cada peça continua sendo sua</h2>
<p>Uma solução não cai do céu. Em qualquer item dela você pode:</p>
<ul>
<li><strong>Travar</strong> o item, pra próxima rodada manter ele.</li>
<li><strong>Proibir</strong> o item, pra próxima rodada se virar sem ele.</li>
<li><strong>Trocar</strong> por outro item do mesmo tipo.</li>
<li><strong>Tirar</strong> o item, ou travar o slot vazio pra nada ocupar ele.</li>
<li>Corrigir os jets dele, quando o seu não é o que está listado.</li>
<li>Mandar pra oficina de forjamagia pra planejar o que você colocaria nele.</li>
</ul>
<p>Aí roda de novo. Esse vai e vem é a ferramenta: você diz o que não curtiu, ela se ajeita.</p>

<h2>Por que o resultado às vezes surpreende</h2>
<p>Se a sugestão parece estranha, geralmente ela está te dizendo algo: seus pesos estão puxando um contra o outro, ou simplesmente não existe equipamento que cumpra tudo de uma vez. Abaixa um controle, sobe outro, proíbe aquele item que você nunca vai farmar, e roda de novo. Depois de duas ou três passadas você tem um set realmente ajustado pra você, não um build meta copiado que todo mundo usa.</p>

<p><em>Quer ver acontecer? <a href="/setup/">Comece um build</a> e veja ele resolver.</em></p>
''',
            },
            'de': {
                'title': 'Wie der Optimierer wirklich arbeitet',
                'desc': "Die meisten Build-Seiten sind eine Tabelle: Du ziehst Items rein, sie addiert. Der Fashionista macht es andersrum, du sagst, was du willst, er findet die Items.",
                'lead': "Die meisten Build-Seiten sind eine hübsche Tabelle: Du ziehst Items rein, sie addiert die Werte. Der Fashionista macht es andersrum, du sagst, was du willst, er findet die Items.",
                'body': '''
<h2>In drei Schritten</h2>
<p>Es gibt keinen Trick zu lernen. Das ganze Werkzeug sind drei Handgriffe.</p>
<ul>
<li><strong>Du sagst, was du willst.</strong> Deine Klasse, deine Stufe, die Werte, die dir wichtig sind, und die Grenzen, unter die du nicht gehen willst: 11 AP, 6 BP, 3500 Vitalität, was dein Build eben braucht.</li>
<li><strong>Der Solver rechnet.</strong> Er liest die echten Item-Daten deiner Spielversion und findet die beste Kombination, die er hinbekommt, und hält sich dabei an jede deiner Bedingungen.</li>
<li><strong>Du behältst die Kontrolle.</strong> Sperre, was du schon besitzt, verbiete, was du nie farmen wirst, tausche oder entferne, was dir nicht passt, und rechne neu. Was herauskommt, ist ein Ausgangspunkt, kein Urteil.</li>
</ul>

<h2>Keine Magie, und nichts erfunden</h2>
<p>Kein Sprachmodell wählt deine Ausrüstung. Deine Prioritäten werden zu Gleichungen und Nebenbedingungen, ein Solver durchsucht die Gegenstände, die du nicht ausgeschlossen hast, und jede Zahl, die er benutzt, stammt aus den Daten des Spiels selbst. So arbeitet der Fashionista seit Februar 2012, damals noch als Programm zum Installieren, also eine ganze Weile bevor das Wort „generiert“ bedeutete, was es heute bedeutet.</p>

<h2>Es ist ein Optimierungsproblem, keine Liste</h2>
<p>Wenn du deine Regler einstellst, gibst du dem Tool im Grunde eine <strong>Punktzahl</strong> für jeden Wert. Dann sucht es das Set mit der höchsten Punktzahl, das sich trotzdem an die harten Regeln des Spiels hält. Das ist echte mathematische Optimierung, dieselbe Sorte Mathe, mit der man Flüge plant oder Lkw belädt, nur eben auf deinen Iop gerichtet.</p>
<p>Die Größe dieser Frage ist einen Moment wert. Eine Figur hat sechzehn Plätze zu füllen. Auf Dofus 3 bietet der Katalog für jeden einzelnen davon weit über hundert Kandidaten, und diese sechzehn Plätze lassen sich auf <strong>mehr als 10 hoch 37</strong> verschiedene Arten füllen, eine 1 mit siebenunddreißig Nullen. Touch und Dofus 2 sind etwas enger, jenseits von 10 hoch 36; Retro, dessen Katalog kleiner ist, kommt immer noch über 10 hoch 28. Nichts könnte die einzeln durchprobieren, und das versucht es auch nicht: Es ermittelt, welches Set gewinnt, ohne sie zu besuchen, so wie man den kürzesten Weg durch eine Stadt beweisen kann, ohne jede Straße abzulaufen.</p>
<p>Eine Suche auf Standard dauert bis zu 90 Sekunden. Wenn niemand wartet, kann sie bis zu 60 Sekunden länger laufen. Hoch und Max geben ihr mehr Zeit. Die meisten Builds sind lange vorher fertig; ein verhedderter liefert das beste in der Zeit gefundene Set statt eines Beweises, und deshalb heißt es hier immer <em>die beste, die es finden kann</em>.</p>

<h2>Warum Gewichten besser ist als rohe Werte</h2>
<p>Sagen wir, Intelligenz ist dir 1 Punkt wert und Vitalität 0,2. Ein Item mit +40 Int und +100 Vita kommt auf 40 + 20 = 60. Eins mit +60 Int und +30 Vita kommt auf 60 + 6 = 66, also gewinnt es, obwohl es weniger Vita hat. Rechne das über sechzehn Plätze, Set-Boni und Dofus hoch, und du bekommst Kombinationen, die kein Mensch von Hand durchprobiert. Genau das ist der Punkt: Du setzt die Prioritäten, es macht den langweiligen Teil.</p>

<h2>Die Regeln, die es nie bricht</h2>
<p>Frei zu optimieren ist leicht; <em>regelkonform</em> zu optimieren ist die Kunst. Der Solver hält deinen Build in der Spur:</p>
<ul>
<li>Die AP-, BP- und Reichweiten-Ziele, die du fixiert hast.</li>
<li>Ein Item pro Platz, zwei verschiedene Ringe, echte Set-Boni.</li>
<li>Die Mindestwerte, die du verlangt hast (etwa "mindestens 3000 LP").</li>
<li>Items, die du verboten oder gesperrt hast, und Bedingungen wie Stufe oder Klassenbeschränkung.</li>
</ul>

<h2>Jedes Teil bleibt deins</h2>
<p>Eine Lösung wird nicht von oben verordnet. Bei jedem Gegenstand darin kannst du:</p>
<ul>
<li>ihn <strong>sperren</strong>, damit der nächste Durchlauf ihn behält;</li>
<li>ihn <strong>verbieten</strong>, damit der nächste Durchlauf ohne ihn auskommt;</li>
<li>ihn gegen einen anderen Gegenstand derselben Art <strong>tauschen</strong>;</li>
<li>ihn <strong>entfernen</strong> oder den Platz leer sperren, damit nichts nachrückt;</li>
<li>seine Werte korrigieren, wenn deiner nicht der ist, der dort steht;</li>
<li>ihn in die Schmiedmagie-Werkbank schicken, um zu planen, was du auf ihn runen würdest.</li>
</ul>
<p>Und dann neu rechnen. Genau dieses Hin und Her ist das Werkzeug: Du sagst, was dir nicht gefiel, es arbeitet drumherum.</p>

<h2>Warum dich das Ergebnis manchmal überrascht</h2>
<p>Wenn der Vorschlag seltsam aussieht, sagt er dir meistens etwas: Deine Gewichte ziehen gegeneinander, oder es gibt schlicht keine Ausrüstung, die alles auf einmal trifft. Regler runter, anderen hoch, das Item verbieten, das du eh nie farmst, und neu rechnen. Nach zwei, drei Durchläufen hast du ein Set, das wirklich auf dich abgestimmt ist, keinen kopierten Meta-Build, den alle anderen tragen.</p>

<p><em>Willst du es live sehen? <a href="/setup/">Starte einen Build</a> und schau ihm beim Lösen zu.</em></p>
''',
            },
        },
    },

    # ------------------------------------------------------------------ #
    'stats-explained': {
        'published': '2026-06-30',
        'i18n': {
            'en': {
                'title': 'Dofus stats, and how much each one is worth',
                'desc': "AP, range, damage, vitality, crits… Dofus throws a lot of numbers at you. A no-nonsense rundown of what actually matters and how to weight it.",
                'lead': "AP, range, damage, vitality, crits… Dofus throws a lot of numbers at you. Here's a no-nonsense rundown of what actually matters and how to weight it.",
                'body': '''
<h2>The kingmakers: AP, MP and range</h2>
<p>These three decide what your character can even do on a turn. One more AP can mean a whole extra spell; one more MP is positioning and kiting; range makes or breaks half the classes in the game. They're scarce, every build fights over them, so in the tool you usually <strong>lock them to a target</strong> rather than weight them: "give me exactly 11 AP and 6 MP, then optimize the rest."</p>

<h2>Your damage element</h2>
<p>Your damage comes from one (or more) of Strength, Intelligence, Agility and Chance, each powering the element that matches it. Pick the element your main spells scale with and lean into it: a focused mono-element build almost always out-damages a smeared multi-element one. Your damage element is the engine of any offensive build, so it deserves a high slider.</p>

<h2>Staying alive</h2>
<p>Vitality is raw HP and it's cheap to stack, but more isn't always better: 1000 extra HP you didn't need is a damage stat you threw away. Resistance (flat and %) is what actually keeps you up in PvP and tough fights. For competitive PvP, weight resistance seriously; for mobbing PvM, you can often get away with less.</p>

<h2>The multipliers: Power, Damage, Crit</h2>
<p>Power boosts all your elemental damage at once and is almost always worth a high weight. Flat Damage (+dmg) is strongest on multi-hit, low-base spells; % damage scales with big hits. The percent-damage stats are a Dofus 2-era feature, so they show up on Dofus 3, the beta and Dofus 2 but not on Touch or Retro, where you lean on Power and flat damage instead. Retro labels Power the way its own game does, % Damage, and that is the row you weight there. Critical hit rate is great <em>if</em> your crits actually add a meaningful bonus: check the spell before you chase it, and note that <a href="/guides/critical-hits/">how critical hits work depends on your version</a>.</p>

<h2>The quiet ones: Wisdom, Prospecting, Initiative, Pods</h2>
<p>Not every build is about damage. Wisdom = XP and resistance to AP/MP loss; Prospecting = drop rate, gold for farmers; Initiative decides turn order; Pods are pure convenience. Give them a small weight when they matter to you and zero when they don't: the optimizer will only chase them if there's no real cost.</p>

<h2>The one rule</h2>
<p>Don't max everything. If every slider is at the top, you've told the tool that nothing matters, which is the same as telling it nothing. Pick your two or three real priorities, weight those high, and let the rest fall where it lands.</p>

<p><em>Ready to put numbers on it? <a href="/setup/">Build it here.</a></em></p>
''',
            },
            'fr': {
                'title': 'Les stats de Dofus, et combien chacune vaut',
                'desc': "PA, portée, dégâts, vitalité, critiques… Dofus te balance un paquet de chiffres. Un topo sans blabla sur ce qui compte vraiment et comment le pondérer.",
                'lead': "PA, portée, dégâts, vitalité, coups critiques… Dofus te balance un paquet de chiffres. Voilà un topo sans blabla sur ce qui compte vraiment et comment le pondérer.",
                'body': '''
<h2>Les rois : PA, PM et portée</h2>
<p>Ces trois-là décident de ce que ton perso peut faire dans un tour, point. Un PA de plus, c'est parfois un sort entier en rab ; un PM de plus, c'est du placement et du kite ; la portée fait ou défait la moitié des classes du jeu. C'est rare, tous les builds se les arrachent, donc dans l'outil tu les <strong>verrouilles à un objectif</strong> plutôt que de les pondérer : "donne-moi exactement 11 PA et 6 PM, puis optimise le reste".</p>

<h2>Ton élément de dégâts</h2>
<p>Tes dégâts viennent d'un (ou plusieurs) parmi Force, Intelligence, Agilité et Chance, chacune alimentant l'élément qui lui correspond. Choisis l'élément sur lequel scalent tes sorts principaux et fonce dessus : un build mono-élément concentré tape presque toujours plus fort qu'un build multi-élément dilué. Ton élément de dégâts est le moteur de tout build offensif, donc il mérite un gros curseur.</p>

<h2>Rester en vie</h2>
<p>La vitalité, c'est des PV bruts et ça s'empile pas cher, mais plus n'est pas toujours mieux : 1000 PV en trop dont t'avais pas besoin, c'est une stat de dégâts jetée à la poubelle. La résistance (fixe et %) c'est ce qui te garde debout en PvP et dans les combats velus. Pour le PvP compétitif, pondère la résistance sérieusement ; en PvM de mob, tu peux souvent t'en passer un peu.</p>

<h2>Les multiplicateurs : Puissance, Dommages, Critique</h2>
<p>La Puissance booste tous tes dégâts élémentaires d'un coup et mérite presque toujours un gros poids. Les Dommages fixes (+dom) sont rois sur les sorts multi-coups à faible base ; les dégâts en % scalent avec les gros coups. Les stats de dégâts en % sont une nouveauté Dofus 2 : on les trouve sur Dofus 3, la bêta et Dofus 2, mais pas sur Touch ni Retro, où tu comptes plutôt sur la Puissance et les dégâts fixes. Retro nomme la Puissance comme son propre jeu, % de dommages, et c'est cette ligne que tu pondères là-bas. Le taux de critique est top <em>si</em> tes crits ajoutent vraiment un bonus qui compte : vérifie le sort avant de courir après, et sache que <a href="/guides/critical-hits/">le fonctionnement des coups critiques dépend de ta version</a>.</p>

<h2>Les discrètes : Sagesse, Prospection, Initiative, Pods</h2>
<p>Tous les builds ne tournent pas autour des dégâts. Sagesse = XP et résistance à la perte de PA/PM ; Prospection = taux de drop, kamas pour les farmeurs ; l'Initiative décide de l'ordre des tours ; les Pods, c'est du confort pur. Mets-leur un petit poids quand ça t'importe et zéro sinon : l'optimiseur ne les chassera que si ça ne coûte rien.</p>

<h2>La seule règle</h2>
<p>Ne monte pas tout à fond. Si tous les curseurs sont au max, t'as dit à l'outil que rien ne compte, ce qui revient à ne rien lui dire. Choisis tes deux-trois vraies priorités, pondère-les haut, et laisse le reste tomber où il tombe.</p>

<p><em>Prêt à mettre des chiffres dessus ? <a href="/setup/">Construis-le ici.</a></em></p>
''',
            },
            'es': {
                'title': 'Las características de Dofus y cuánto vale cada una',
                'desc': "PA, alcance, daño, vitalidad, críticos… Dofus te tira un montón de números. Un repaso sin rodeos de lo que importa de verdad y cómo ponderarlo.",
                'lead': "PA, alcance, daño, vitalidad, críticos… Dofus te tira un montón de números. Aquí va un repaso sin rodeos de lo que importa de verdad y cómo ponderarlo.",
                'body': '''
<h2>Los que mandan: PA, PM y alcance</h2>
<p>Estos tres deciden lo que tu personaje puede hacer en un turno, y punto. Un PA más a veces es un hechizo entero extra; un PM más es colocación y kiteo; el alcance hace o deshace a la mitad de las clases del juego. Son escasos, todos los builds se pelean por ellos, así que en la herramienta normalmente los <strong>bloqueas a un objetivo</strong> en vez de ponderarlos: "dame exactamente 11 PA y 6 PM, y luego optimiza el resto".</p>

<h2>Tu elemento de daño</h2>
<p>Tu daño sale de uno (o varios) entre Fuerza, Inteligencia, Agilidad y Suerte, y cada una alimenta el elemento que le corresponde. Elige el elemento con el que escalan tus hechizos principales y ve a por él: un build monoelemento concentrado casi siempre pega más que uno multielemento diluido. Tu elemento de daño es el motor de cualquier build ofensivo, así que merece un deslizador alto.</p>

<h2>Seguir vivo</h2>
<p>La vitalidad son PdV en bruto y apilarla es barato, pero más no siempre es mejor: 1000 PdV de más que no necesitabas es una característica de daño tirada a la basura. La resistencia (fija y %) es lo que de verdad te mantiene en pie en PvP y en peleas duras. Para el PvP competitivo, pondera la resistencia en serio; en PvM de mobeo, muchas veces puedes ir con menos.</p>

<h2>Los multiplicadores: Potencia, Daños, Crítico</h2>
<p>La Potencia sube todo tu daño elemental de golpe y casi siempre merece un peso alto. Los Daños fijos (+daño) brillan en hechizos multigolpe de base baja; el daño en % escala con los golpazos. Las características de daño en % son una novedad de Dofus 2: aparecen en Dofus 3, la beta y Dofus 2, pero no en Touch ni Retro, donde te apoyas en la Potencia y el daño fijo. Retro nombra la Potencia como su propio juego, % de daños, y esa es la línea que ponderas allí. La tasa de crítico es genial <em>si</em> tus críticos suman un bonus que de verdad cuenta: mira el hechizo antes de ir a por ella, y ten en cuenta que <a href="/guides/critical-hits/">cómo funcionan los golpes críticos depende de tu versión</a>.</p>

<h2>Las calladas: Sabiduría, Prospección, Iniciativa, Pods</h2>
<p>No todos los builds van de daño. Sabiduría = XP y resistencia a la pérdida de PA/PM; Prospección = tasa de drop, kamas para farmers; la Iniciativa decide el orden de turnos; los Pods son comodidad pura. Dales un peso pequeño cuando te importan y cero cuando no: el optimizador solo irá a por ellos si no cuesta nada.</p>

<h2>La única regla</h2>
<p>No lo subas todo al máximo. Si todos los deslizadores están arriba, le has dicho a la herramienta que nada importa, que es lo mismo que no decirle nada. Elige tus dos o tres prioridades reales, ponderalas alto, y deja que el resto caiga donde caiga.</p>

<p><em>¿Listo para ponerle números? <a href="/setup/">Constrúyelo aquí.</a></em></p>
''',
            },
            'pt': {
                'title': 'Os atributos de Dofus e quanto cada um vale',
                'desc': "PA, alcance, dano, vitalidade, críticos… Dofus joga um monte de números em você. Um resumo sem enrolação do que importa e como ponderar.",
                'lead': "PA, alcance, dano, vitalidade, críticos… Dofus joga um monte de números em você. Aqui vai um resumo sem enrolação do que importa de verdade e como ponderar.",
                'body': '''
<h2>Os que mandam: PA, PM e alcance</h2>
<p>Esses três decidem o que seu personagem consegue fazer num turno, ponto. Um PA a mais às vezes é um feitiço inteiro extra; um PM a mais é posicionamento e kite; o alcance faz ou quebra metade das classes do jogo. São escassos, todo build briga por eles, então na ferramenta você geralmente os <strong>trava num objetivo</strong> em vez de ponderar: "me dá exatamente 11 PA e 6 PM, e depois otimiza o resto".</p>

<h2>Seu elemento de dano</h2>
<p>Seu dano vem de um (ou mais) entre Força, Inteligência, Agilidade e Sorte, e cada uma alimenta o elemento que lhe corresponde. Escolha o elemento com que seus feitiços principais escalam e vá fundo nele: um build mono-elemento concentrado quase sempre bate mais que um multi-elemento diluído. Seu elemento de dano é o motor de qualquer build ofensivo, então merece um controle alto.</p>

<h2>Continuar vivo</h2>
<p>Vitalidade é PV cru e empilhar é barato, mas mais nem sempre é melhor: 1000 PV a mais de que você não precisava é um atributo de dano jogado fora. Resistência (fixa e %) é o que de fato te mantém em pé no PvP e em lutas pesadas. Pro PvP competitivo, pondere resistência a sério; em PvM de mob, muitas vezes dá pra ir com menos.</p>

<h2>Os multiplicadores: Potência, Danos, Crítico</h2>
<p>A Potência aumenta todo o seu dano elemental de uma vez e quase sempre merece um peso alto. Danos fixos (+dano) brilham em feitiços multi-golpe de base baixa; dano em % escala com golpes grandes. As estatísticas de dano em % são uma novidade do Dofus 2: aparecem no Dofus 3, no beta e no Dofus 2, mas não no Touch nem no Retro, onde você conta com a Potência e o dano fixo. O Retro chama a Potência como o próprio jogo, % de dano, e é essa a linha que você pondera lá. A taxa de crítico é ótima <em>se</em> seus críticos somam um bônus que conta de verdade: confira o feitiço antes de correr atrás, e saiba que <a href="/guides/critical-hits/">como os golpes críticos funcionam depende da sua versão</a>.</p>

<h2>Os quietos: Sabedoria, Prospecção, Iniciativa, Pods</h2>
<p>Nem todo build é sobre dano. Sabedoria = XP e resistência à perda de PA/PM; Prospecção = taxa de drop, kamas pros farmers; a Iniciativa decide a ordem dos turnos; os Pods são puro conforto. Dê um peso pequeno quando importam e zero quando não: o otimizador só vai atrás deles se não custar nada.</p>

<h2>A única regra</h2>
<p>Não suba tudo no máximo. Se todos os controles estão no topo, você disse pra ferramenta que nada importa, o que é o mesmo que não dizer nada. Escolha suas duas ou três prioridades reais, pondere alto, e deixe o resto cair onde cair.</p>

<p><em>Pronto pra colocar números nisso? <a href="/setup/">Monte aqui.</a></em></p>
''',
            },
            'de': {
                'title': 'Dofus-Werte und wie viel jeder wert ist',
                'desc': "AP, Reichweite, Schaden, Vitalität, Kritische… Dofus wirft dir viele Zahlen hin. Ein klarer Überblick, was wirklich zählt und wie du es gewichtest.",
                'lead': "AP, Reichweite, Schaden, Vitalität, Kritische… Dofus wirft dir eine Menge Zahlen hin. Hier ist ein klarer Überblick, was wirklich zählt und wie du es gewichtest.",
                'body': '''
<h2>Die Königsmacher: AP, BP und Reichweite</h2>
<p>Diese drei entscheiden, was deine Figur in einer Runde überhaupt tun kann. Ein AP mehr ist manchmal ein ganzer zusätzlicher Zauber; ein BP mehr ist Positionierung und Kiten; Reichweite macht oder bricht die Hälfte der Klassen im Spiel. Sie sind knapp, jeder Build kämpft darum, deshalb <strong>fixierst</strong> du sie im Tool meist auf ein Ziel, statt sie zu gewichten: "gib mir genau 11 AP und 6 BP, dann optimiere den Rest".</p>

<h2>Dein Schadenselement</h2>
<p>Dein Schaden kommt aus einem (oder mehreren) von Stärke, Intelligenz, Flinkheit und Glück, und jede treibt das Element an, das zu ihr passt. Wähl das Element, mit dem deine Hauptzauber skalieren, und zieh es durch: ein fokussierter Mono-Element-Build macht fast immer mehr Schaden als ein verwässerter Multi-Element-Build. Dein Schadenselement ist der Motor jedes Angriffs-Builds, also verdient es einen hohen Regler.</p>

<h2>Am Leben bleiben</h2>
<p>Vitalität ist rohes LP und billig zu stapeln, aber mehr ist nicht immer besser: 1000 LP zu viel, die du nicht gebraucht hast, sind ein weggeworfener Schadenswert. Resistenz (fix und %) ist das, was dich in PvP und harten Kämpfen wirklich oben hält. Für kompetitives PvP gewichte Resistenz ernsthaft; beim Mob-PvM kommst du oft mit weniger aus.</p>

<h2>Die Multiplikatoren: Schlagkraft, Schaden, Kritisch</h2>
<p>Schlagkraft hebt deinen gesamten Elementarschaden auf einmal und verdient fast immer ein hohes Gewicht. Fixer Schaden (+Schaden) ist am stärksten bei Multi-Treffer-Zaubern mit niedriger Basis; %-Schaden skaliert mit großen Treffern. Die Prozent-Schadenswerte sind eine Dofus-2-Neuerung: sie tauchen auf Dofus 3, der Beta und Dofus 2 auf, aber nicht auf Touch oder Retro, wo du stattdessen auf Schlagkraft und festen Schaden setzt. Retro benennt die Schlagkraft wie sein eigenes Spiel, % Schaden, und das ist die Zeile, die du dort gewichtest. Kritische Trefferrate ist super, <em>wenn</em> deine Kritischen wirklich einen spürbaren Bonus draufpacken: schau den Zauber an, bevor du ihr hinterherjagst, und beachte, dass <a href="/guides/critical-hits/">wie kritische Treffer funktionieren, von deiner Version abhängt</a>.</p>

<h2>Die Leisen: Weisheit, Prospektion, Initiative, Trageleistung</h2>
<p>Nicht jeder Build dreht sich um Schaden. Weisheit = EP und Resistenz gegen AP- und BP-Entzug; Prospektion = Drop-Rate, Kamas für Farmer; Initiative entscheidet die Zugreihenfolge; Trageleistung ist purer Komfort. Gib ihnen ein kleines Gewicht, wenn sie dir wichtig sind, und null, wenn nicht: der Optimierer jagt ihnen nur nach, wenn es nichts kostet.</p>

<h2>Die eine Regel</h2>
<p>Stell nicht alles auf Maximum. Wenn jeder Regler oben ist, hast du dem Tool gesagt, dass nichts zählt, und das ist dasselbe, wie ihm gar nichts zu sagen. Wähl deine zwei, drei echten Prioritäten, gewichte die hoch, und lass den Rest fallen, wo er fällt.</p>

<p><em>Bereit, Zahlen draufzulegen? <a href="/setup/">Bau es hier.</a></em></p>
''',
            },
        },
    },

    # ------------------------------------------------------------------ #
    'versions-explained': {
        'published': '2026-06-30',
        'i18n': {
            'en': {
                'title': "[[versions:plain]]: which do you play?",
                'desc': "One thing that sets the Fashionista apart: it covers [[versions:count]] flavors of Dofus, not just the live one. Here's what each is, who plays it, and how to switch.",
                'lead': "One thing that sets the Fashionista apart: it covers [[versions:count]] flavors of Dofus, not just the live one. Here's the quick map so you optimize on the right data.",
                'body': '''
<h2>Why this even matters</h2>
<p>Item stats, recipes and spells are different across versions. A build that's perfect on the live game can be nonsense on Retro, where half the items don't exist and the rules are old-school. So the first thing to get right is: which version are you actually playing? Pick it when you create a build, or switch any time with the version selector at the top of the page.</p>

<h2>Dofus 3 (live)</h2>
<p>The current game. This is the default, kept up to date with the latest patch and the newest items. If you just play Dofus on a regular server, this is you.</p>

<h2>Beta</h2>
<p>The test server, where Ankama trials upcoming changes before they go live. Handy if you want to plan a build around what's coming. Just remember the data moves around and can change overnight: it's a preview, not gospel.</p>

<h2>Dofus 2</h2>
<p>The classic 2.x era many players still think of as "real" Dofus. Different item pool and balance from Dofus 3, so it gets its own dataset.</p>

<h2>Retro (1.29)</h2>
<p>Dofus Retro: the old-school 1.29 servers. Way fewer items, no elemental damage runes, simpler everything. The optimizer knows the 1.29 rules, so it won't suggest gear or stats that didn't exist back then.</p>

[[if-readable:retrobeta]]<h2>Retro Beta</h2>
<p>The test server of Dofus Retro, where Ankama tries the next Retro update, with its new items and pets, before it reaches the live servers. Same 1.29 rules as Retro and its own dataset, so you can plan a Retro build around what is coming. Same warning as any beta: the data moves around and can change overnight.</p>

[[/if-readable]]<h2>Touch</h2>
<p>Dofus Touch, the mobile version, which sits on its own balance and item list (some trophies, for instance, cap set bonuses differently). Its own dataset too, so your mobile builds are accurate.</p>

[[if-readable:touchbeta]]<h2>Touch Beta</h2>
<p>The early test channel of Dofus Touch, where Ankama tries new content before it reaches the stores, such as the Bellaphone class. It has its own dataset, so you can plan a Touch build around what is coming. Same warning as any beta: the data moves around and can change overnight.</p>

[[/if-readable]]<p><em>On the right version? <a href="/setup/">Create your build</a> and the tool only shows what exists there.</em></p>
''',
            },
            'fr': {
                'title': "[[versions:plain]] : ta version ?",
                'desc': "Dofus Fashionista couvre [[versions:count]] versions de Dofus, pas juste la live. Voilà ce qu'est chacune, qui y joue, et comment switcher.",
                'lead': "Un truc qui distingue Dofus Fashionista : le site couvre [[versions:count]] versions de Dofus, pas juste la live. Voilà la carte rapide pour optimiser sur les bonnes données.",
                'body': '''
<h2>Pourquoi ça compte</h2>
<p>Les stats des items, les recettes et les sorts changent d'une version à l'autre. Un build parfait sur la live peut être n'importe quoi sur Retro, où la moitié des items n'existe pas et où les règles sont à l'ancienne. Donc le premier truc à caler, c'est : tu joues à quelle version, vraiment ? Choisis-la en créant ton build, ou change quand tu veux avec le sélecteur de version en haut de la page.</p>

<h2>Dofus 3 (live)</h2>
<p>Le jeu actuel. C'est la version sélectionnée par défaut, tenue à jour avec le dernier patch et les derniers items. Si tu joues juste à Dofus sur un serveur classique, c'est toi.</p>

<h2>Beta</h2>
<p>Le serveur de test, là où Ankama essaie les changements à venir avant qu'ils passent en live. Pratique pour préparer un build autour de ce qui arrive. Garde juste en tête que la donnée bouge et peut changer du jour au lendemain : c'est un aperçu, pas parole d'évangile.</p>

<h2>Dofus 2</h2>
<p>L'ère classique 2.x que beaucoup considèrent encore comme le "vrai" Dofus. Pool d'items et équilibrage différents de Dofus 3, donc elle a son propre jeu de données.</p>

<h2>Retro (1.29)</h2>
<p>Dofus Retro : les serveurs 1.29 à l'ancienne. Beaucoup moins d'items, pas de runes de dégâts élémentaires, tout plus simple. L'optimiseur connaît les règles 1.29, donc il ne te proposera pas un stuff ou des stats qui n'existaient pas à l'époque.</p>

[[if-readable:retrobeta]]<h2>Retro Beta</h2>
<p>Le serveur de test de Dofus Retro, là où Ankama essaie la prochaine mise à jour de Retro, avec ses nouveaux items et familiers, avant qu'elle passe en live. Mêmes règles 1.29 que Retro, avec son propre jeu de données, donc tu peux préparer un build Retro autour de ce qui arrive. Même avertissement que pour toute bêta : la donnée bouge et peut changer du jour au lendemain.</p>

[[/if-readable]]<h2>Touch</h2>
<p>Dofus Touch, la version mobile, avec son propre équilibrage et sa propre liste d'items (certains trophées, par exemple, plafonnent les bonus de panoplie différemment). Son propre jeu de données aussi, pour que tes builds mobile soient justes.</p>

[[if-readable:touchbeta]]<h2>Touch Beta</h2>
<p>Le canal de test de Dofus Touch, là où Ankama essaie du nouveau contenu avant qu'il arrive sur les stores, comme la classe Bellaphone. Il a son propre jeu de données, donc tu peux préparer un build Touch autour de ce qui arrive. Même avertissement que pour toute bêta : la donnée bouge et peut changer du jour au lendemain.</p>

[[/if-readable]]<p><em>Sur la bonne version ? <a href="/setup/">Crée ton build</a> et l'outil n'affiche que ce qui existe là-bas.</em></p>
''',
            },
            'es': {
                'title': '[[versions:plain]]: ¿en cuál juegas?',
                'desc': "Algo que distingue a Dofus Fashionista: cubre [[versions:count]] versiones de Dofus, no solo la live. Aquí tienes qué es cada una, quién la juega y cómo cambiar.",
                'lead': "Algo que distingue a Dofus Fashionista: cubre [[versions:count]] versiones de Dofus, no solo la live. Aquí va el mapa rápido para que optimices con los datos correctos.",
                'body': '''
<h2>Por qué importa</h2>
<p>Las características de los objetos, las recetas y los hechizos cambian entre versiones. Un build perfecto en la live puede ser un disparate en Retro, donde la mitad de los objetos no existe y las reglas son a la antigua. Así que lo primero que hay que acertar es: ¿en qué versión juegas de verdad? Elígela al crear el build, o cámbiala cuando quieras con el selector de versión arriba.</p>

<h2>Dofus 3 (live)</h2>
<p>El juego actual. Es la opción por defecto, al día con el último parche y los objetos más nuevos. Si juegas a Dofus en un servidor normal, esta eres tú.</p>

<h2>Beta</h2>
<p>El servidor de pruebas, donde Ankama ensaya los cambios que vienen antes de que lleguen a la live. Útil para planear un build alrededor de lo que viene. Solo recuerda que los datos se mueven y pueden cambiar de un día para otro: es un adelanto, no una verdad absoluta.</p>

<h2>Dofus 2</h2>
<p>La era clásica 2.x que muchos siguen considerando el "Dofus de verdad". Conjunto de objetos y balance distintos de Dofus 3, así que tiene su propio conjunto de datos.</p>

<h2>Retro (1.29)</h2>
<p>Dofus Retro: los servidores 1.29 de la vieja escuela. Muchos menos objetos, sin runas de daño elemental, todo más simple. El optimizador conoce las reglas de 1.29, así que no te sugerirá equipo ni características que no existían entonces.</p>

[[if-readable:retrobeta]]<h2>Retro Beta</h2>
<p>El servidor de pruebas de Dofus Retro, donde Ankama prueba la próxima actualización de Retro, con sus nuevos objetos y mascotas, antes de que llegue a la live. Las mismas reglas de 1.29 que Retro y su propio conjunto de datos, así que puedes preparar un build de Retro en torno a lo que viene. La misma advertencia que con cualquier beta: los datos cambian y pueden variar de la noche a la mañana.</p>

[[/if-readable]]<h2>Touch</h2>
<p>Dofus Touch, la versión móvil, con su propio balance y lista de objetos (algunos trofeos, por ejemplo, limitan los bonus de set de otra forma). También con su propio conjunto de datos, para que tus builds de móvil sean exactos.</p>

[[if-readable:touchbeta]]<h2>Touch Beta</h2>
<p>El canal de pruebas de Dofus Touch, donde Ankama prueba contenido nuevo antes de que llegue a las tiendas, como la clase Bellaphone. Tiene su propio conjunto de datos, así que puedes preparar un build de Touch en torno a lo que viene. La misma advertencia que con cualquier beta: los datos cambian y pueden variar de la noche a la mañana.</p>

[[/if-readable]]<p><em>¿En la versión correcta? <a href="/setup/">Crea tu build</a> y la herramienta solo mostrará lo que existe ahí.</em></p>
''',
            },
            'pt': {
                'title': '[[versions:plain]]: em qual você joga?',
                'desc': "Uma coisa que diferencia o Fashionista: ele cobre [[versions:count]] versões de Dofus, não só a live. Veja o que é cada uma, quem joga e como trocar.",
                'lead': "Uma coisa que diferencia o Fashionista: ele cobre [[versions:count]] versões de Dofus, não só a live. Aqui vai o mapa rápido pra você otimizar com os dados certos.",
                'body': '''
<h2>Por que isso importa</h2>
<p>Os atributos dos itens, as receitas e os feitiços mudam de uma versão pra outra. Um build perfeito na live pode ser uma furada no Retro, onde metade dos itens não existe e as regras são old-school. Então a primeira coisa a acertar é: em qual versão você joga de verdade? Escolha ao criar o build, ou troque quando quiser no seletor de versão no topo da página.</p>

<h2>Dofus 3 (live)</h2>
<p>O jogo atual. É o padrão, mantido em dia com o último patch e os itens mais novos. Se você joga Dofus num servidor normal, é você.</p>

<h2>Beta</h2>
<p>O servidor de testes, onde a Ankama experimenta as mudanças que vêm aí antes de irem pra live. Útil pra planejar um build em torno do que está chegando. Só lembre que os dados mudam e podem virar de uma hora pra outra: é uma prévia, não verdade absoluta.</p>

<h2>Dofus 2</h2>
<p>A era clássica 2.x que muita gente ainda considera o "Dofus de verdade". Conjunto de itens e balanceamento diferentes do Dofus 3, então tem seu próprio conjunto de dados.</p>

<h2>Retro (1.29)</h2>
<p>Dofus Retro: os servidores 1.29 da velha escola. Muito menos itens, sem runas de dano elemental, tudo mais simples. O otimizador conhece as regras da 1.29, então não vai sugerir equipamento nem atributos que não existiam na época.</p>

[[if-readable:retrobeta]]<h2>Retro Beta</h2>
<p>O servidor de testes do Dofus Retro, onde a Ankama experimenta a próxima atualização do Retro, com seus novos itens e mascotes, antes de ir pra live. As mesmas regras da 1.29 que o Retro, com seu próprio conjunto de dados, então você pode planejar um build de Retro em torno do que está chegando. O mesmo aviso de qualquer beta: os dados mudam e podem variar de um dia pro outro.</p>

[[/if-readable]]<h2>Touch</h2>
<p>Dofus Touch, a versão mobile, com seu próprio balanceamento e lista de itens (alguns troféus, por exemplo, limitam os bônus de conjunto de outro jeito). Também com seu próprio conjunto de dados, pra seus builds de celular saírem certos.</p>

[[if-readable:touchbeta]]<h2>Touch Beta</h2>
<p>O canal de testes do Dofus Touch, onde a Ankama experimenta conteúdo novo antes de ele chegar às lojas, como a classe Beléfone. Tem seu próprio conjunto de dados, então você pode planejar um build de Touch em torno do que está chegando. O mesmo aviso de qualquer beta: os dados mudam e podem variar de um dia pro outro.</p>

[[/if-readable]]<p><em>Na versão certa? <a href="/setup/">Crie seu build</a> e a ferramenta só mostra o que existe ali.</em></p>
''',
            },
            'de': {
                'title': '[[versions:plain]]: welches spielst du?',
                'desc': "Eine Sache hebt den Fashionista ab: Er deckt [[versions:count]] Dofus-Varianten ab, nicht nur die Live-Version. Was jede ist, wer sie spielt und wie du umschaltest.",
                'lead': "Eine Sache hebt den Fashionista ab: Er deckt [[versions:count]] Spielarten von Dofus ab, nicht nur die Live-Version. Hier ist die schnelle Übersicht, damit du mit den richtigen Daten optimierst.",
                'body': '''
<h2>Warum das überhaupt wichtig ist</h2>
<p>Item-Werte, Rezepte und Zauber unterscheiden sich zwischen den Versionen. Ein Build, der auf dem Live-Spiel perfekt ist, kann auf Retro Unsinn sein, wo die Hälfte der Items nicht existiert und die Regeln altmodisch sind. Das Erste, was du richtig setzen musst, ist also: Welche Version spielst du eigentlich? Wähl sie beim Anlegen eines Builds, oder wechsle jederzeit mit der Versionsauswahl oben auf der Seite.</p>

<h2>Dofus 3 (live)</h2>
<p>Das aktuelle Spiel. Das ist die Voreinstellung, auf dem neuesten Patch gehalten, mit den neuesten Items. Wenn du einfach Dofus auf einem normalen Server spielst, bist das du.</p>

<h2>Beta</h2>
<p>Der Testserver, auf dem Ankama kommende Änderungen ausprobiert, bevor sie live gehen. Praktisch, um einen Build um das zu planen, was kommt. Denk nur dran, dass sich die Daten verschieben und über Nacht ändern können: es ist eine Vorschau, kein Evangelium.</p>

<h2>Dofus 2</h2>
<p>Die klassische 2.x-Ära, die viele immer noch als das "echte" Dofus sehen. Anderer Item-Pool und Balance als Dofus 3, also bekommt es seinen eigenen Datensatz.</p>

<h2>Retro (1.29)</h2>
<p>Dofus Retro: die altmodischen 1.29-Server. Viel weniger Items, keine Elementarschaden-Runen, alles simpler. Der Optimierer kennt die 1.29-Regeln und schlägt dir daher keine Ausrüstung oder Werte vor, die es damals nicht gab.</p>

[[if-readable:retrobeta]]<h2>Retro Beta</h2>
<p>Der Testserver von Dofus Retro, auf dem Ankama das nächste Retro-Update mit seinen neuen Items und Vertrauten ausprobiert, bevor es live geht. Dieselben 1.29-Regeln wie Retro und ein eigener Datensatz, also kannst du einen Retro-Build um das planen, was kommt. Dieselbe Warnung wie bei jeder Beta: Die Daten verschieben sich und können über Nacht wechseln.</p>

[[/if-readable]]<h2>Touch</h2>
<p>Dofus Touch, die mobile Version, mit eigener Balance und Item-Liste (manche Trophäen deckeln zum Beispiel Set-Boni anders). Ebenfalls mit eigenem Datensatz, damit deine Mobile-Builds stimmen.</p>

[[if-readable:touchbeta]]<h2>Touch Beta</h2>
<p>Der Testkanal von Dofus Touch, auf dem Ankama neue Inhalte ausprobiert, bevor sie in die Stores kommen, etwa die Klasse Bellaphone. Er hat seinen eigenen Datensatz, also kannst du einen Touch-Build um das planen, was kommt. Dieselbe Warnung wie bei jeder Beta: Die Daten verschieben sich und können über Nacht wechseln.</p>

[[/if-readable]]<p><em>Auf der richtigen Version? <a href="/setup/">Erstell deinen Build</a> und das Tool zeigt nur, was es dort gibt.</em></p>
''',
            },
        },
    },

    # ------------------------------------------------------------------ #
    # Retro has no Kolossium, alliances or prisms
    'game-modes': {
        'published': '2026-07-01',
        'version_groups': {'retro': 'retro'},
        'i18n_by_group': {
            'modern': {
            'en': {
                'title': "Building for PvM, PvP and Kolossium",
                'desc': "The same character needs a different build for farming dungeons, dueling, or grinding Kolossium. How to weight each one without rebuilding from scratch.",
                'lead': "The same character needs a different build depending on whether you're farming dungeons, dueling, or grinding Kolossium. Same items, different priorities: here's how to weight each.",
                'body': '''
<h2>Why one build isn't enough</h2>
<p>Your gear doesn't change, but what you ask of it does. A PvM farm set wants to delete monsters before they matter; a Kolossium set wants to still be standing on turn ten. Pour the same items into both and you'll be mediocre at each. The trick isn't owning three sets, it's telling the optimizer what <strong>this</strong> set is for and saving it as its own build.</p>

<h2>PvM: kill fast, survive enough</h2>
<p>Against monsters you usually know the fight, so you can lean into offense. Weight your element and Power high, push flat and percent damage, and keep just enough vitality and resistance to clear the dungeon you actually run. No opponent is reading your build, so dumping defensive stats for raw damage is often correct. Lock your AP, MP and range to hit your spell combo, then let the tool pour everything else into killing power.</p>

<h2>PvP and Kolossium: resistance wins games</h2>
<p>Now someone is actively trying to ruin your turn. Flat and percent resistance jump to the top of your weights: surviving a burst is worth more than a slightly bigger hit you might not land. Wisdom matters too: it cuts how much AP and MP an enemy can strip from you, and getting locked out of your kit loses fights. Keep your damage element, but balance it against staying alive, and value range and MP for the positioning game.</p>

<h2>The three you always lock</h2>
<p>Whatever the mode, AP, MP and range are targets, not sliders. Decide the breakpoints your spells need (say 11 AP, 6 MP, 4 range) and lock them. The optimizer then spends every remaining stat point on what changes between modes, instead of wasting gear hitting an AP number you never asked for.</p>

<h2>Do it in the tool</h2>
<p>Make one build per mode. Start from your PvM set, duplicate it, drag resistance and Wisdom up, drag a little damage down, and re-tailor, you've got a Kolossium variant in under a minute. Then throw both into the <a href="/choose_compare_sets/">comparison</a> to see exactly what you trade. That side-by-side is the fastest way to understand your own build.</p>

<p><em>Pick a mode and tune it: <a href="/setup/">start a build.</a></em></p>
''',
            },
            'fr': {
                'title': "Optimiser son stuff pour le PvM, le PvP et le Kolizéum",
                'desc': "Le même perso a besoin d'un build différent pour farmer du donjon, dueller ou grind le Kolizéum. Comment pondérer chacun sans tout refaire de zéro.",
                'lead': "Le même perso a besoin d'un build différent selon que tu farmes du donjon, que tu duelles ou que tu grind le Kolizéum. Mêmes items, priorités différentes : voilà comment pondérer chacun.",
                'body': '''
<h2>Pourquoi un seul build ne suffit pas</h2>
<p>Ton stuff ne change pas, mais ce que tu lui demandes, si. Un stuff de farm PvM veut effacer les monstres avant qu'ils comptent ; un stuff Kolizéum veut être encore debout au tour dix. Mets les mêmes items dans les deux et tu seras moyen partout. L'astuce, c'est pas d'avoir trois stuffs, c'est de dire à l'optimiseur à quoi sert <strong>ce</strong> stuff-là et de le sauvegarder comme build à part.</p>

<h2>PvM : tuer vite, survivre assez</h2>
<p>Contre les monstres tu connais souvent le combat, donc tu peux miser sur l'attaque. Pondère ton élément et la Puissance haut, pousse les dommages fixes et en %, et garde juste assez de vita et de résistance pour clean le donjon que tu fais vraiment. Personne ne lit ton build en face, donc sacrifier du défensif pour du dégât brut est souvent le bon choix. Verrouille tes PA, PM et portée pour sortir ton combo, puis laisse l'outil tout mettre dans la puissance de frappe.</p>

<h2>PvP et Kolizéum : la résistance gagne les matchs</h2>
<p>Là, quelqu'un essaie activement de pourrir ton tour. La résistance fixe et en % grimpe en haut de tes poids : encaisser un burst vaut plus qu'un coup à peine plus gros que tu vas peut-être rater. La Sagesse compte aussi : elle réduit les PA et PM qu'un ennemi peut te retirer, et se faire lock hors de son kit, ça perd des combats. Garde ton élément de dégâts, mais équilibre-le avec la survie, et valorise la portée et les PM pour le jeu de placement.</p>

<h2>Les trois que tu verrouilles toujours</h2>
<p>Peu importe le mode, PA, PM et portée sont des objectifs, pas des curseurs. Décide les paliers dont tes sorts ont besoin (genre 11 PA, 6 PM, 4 de portée) et verrouille-les. L'optimiseur dépense alors chaque point de stat restant sur ce qui change entre les modes, au lieu de gaspiller du stuff à atteindre un nombre de PA que t'as pas demandé.</p>

<h2>Fais-le dans l'outil</h2>
<p>Crée un build par mode. Pars de ton stuff PvM, duplique-le, monte la résistance et la Sagesse, baisse un peu les dégâts, et retaille, t'as une variante Kolizéum en moins d'une minute. Puis balance les deux dans le <a href="/choose_compare_sets/">comparateur</a> pour voir exactement ce que tu échanges. Ce côte-à-côte, c'est le moyen le plus rapide de comprendre ton propre build.</p>

<p><em>Choisis un mode et règle-le : <a href="/setup/">lance un build.</a></em></p>
''',
            },
            'es': {
                'title': "Optimizar tu build para PvM, PvP y Koliseo",
                'desc': "El mismo personaje necesita un build distinto para farmear mazmorras, duelear o grindear Koliseo. Cómo ponderar cada uno sin rehacerlo todo de cero.",
                'lead': "El mismo personaje necesita un build distinto según si farmeas mazmorras, dueleas o grindeas Koliseo. Mismos objetos, prioridades distintas: aquí tienes cómo ponderar cada uno.",
                'body': '''
<h2>Por qué un solo build no basta</h2>
<p>Tu equipo no cambia, pero lo que le pides sí. Un set de farmeo PvM quiere borrar a los monstruos antes de que importen; un set de Koliseo quiere seguir en pie en el turno diez. Mete los mismos objetos en ambos y serás mediocre en los dos. El truco no es tener tres sets, es decirle al optimizador para qué sirve <strong>este</strong> set y guardarlo como su propio build.</p>

<h2>PvM: matar rápido, sobrevivir lo justo</h2>
<p>Contra monstruos sueles conocer la pelea, así que puedes apostar por el ataque. Pondera tu elemento y la Potencia alto, sube el daño fijo y en %, y guarda solo la vita y resistencia que necesites para limpiar la mazmorra que de verdad haces. Nadie lee tu build enfrente, así que sacrificar defensa por daño bruto suele ser lo correcto. Bloquea tus PA, PM y alcance para sacar tu combo, y deja que la herramienta lo meta todo en poder de daño.</p>

<h2>PvP y Koliseo: la resistencia gana partidas</h2>
<p>Ahora alguien intenta activamente arruinarte el turno. La resistencia fija y en % sube a lo más alto de tus pesos: aguantar un burst vale más que un golpe algo mayor que quizá falles. La Sabiduría también cuenta: reduce los PA y PM que un enemigo puede quitarte, y quedarte bloqueado fuera de tu kit pierde combates. Mantén tu elemento de daño, pero equilíbralo con sobrevivir, y valora el alcance y los PM para el juego de posición.</p>

<h2>Los tres que siempre bloqueas</h2>
<p>Da igual el modo, PA, PM y alcance son objetivos, no deslizadores. Decide los umbrales que tus hechizos necesitan (pongamos 11 PA, 6 PM, 4 de alcance) y bloquéalos. El optimizador gasta entonces cada punto restante en lo que cambia entre modos, en vez de malgastar equipo llegando a un número de PA que no pediste.</p>

<h2>Hazlo en la herramienta</h2>
<p>Haz un build por modo. Parte de tu set PvM, duplícalo, sube resistencia y Sabiduría, baja un poco el daño, y vuelve a crear el set, tienes una variante de Koliseo en menos de un minuto. Luego mete ambos en el <a href="/choose_compare_sets/">comparador</a> para ver exactamente qué cambias. Ese lado a lado es la forma más rápida de entender tu propio build.</p>

<p><em>Elige un modo y ajústalo: <a href="/setup/">empieza un build.</a></em></p>
''',
            },
            'pt': {
                'title': "Otimizar seu build para PvM, PvP e Koliseu",
                'desc': "O mesmo personagem precisa de um build diferente conforme você farma masmorra, duela ou grinda Koliseu. Veja como ponderar cada um sem refazer tudo do zero.",
                'lead': "O mesmo personagem precisa de um build diferente conforme você farma masmorra, duela ou grinda Koliseu. Mesmos itens, prioridades diferentes: veja como ponderar cada um.",
                'body': '''
<h2>Por que um build só não basta</h2>
<p>Seu equipamento não muda, mas o que você pede dele muda. Um set de farm PvM quer apagar os monstros antes que eles importem; um set de Koliseu quer continuar de pé no turno dez. Coloque os mesmos itens nos dois e você fica mediano em ambos. O truque não é ter três sets, é dizer ao otimizador pra que serve <strong>este</strong> set e salvá-lo como um build próprio.</p>

<h2>PvM: matar rápido, sobreviver o suficiente</h2>
<p>Contra monstros você costuma conhecer a luta, então dá pra apostar no ataque. Pondere seu elemento e a Potência alto, suba o dano fixo e em %, e mantenha só a vita e resistência que precisa pra limpar a masmorra que você realmente faz. Ninguém lê seu build do outro lado, então sacrificar defesa por dano bruto costuma ser o certo. Trave seus PA, PM e alcance pra sair seu combo, e deixe a ferramenta jogar todo o resto em dano.</p>

<h2>PvP e Koliseu: resistência ganha partidas</h2>
<p>Agora alguém está tentando ativamente estragar seu turno. Resistência fixa e em % sobe pro topo dos seus pesos: aguentar um burst vale mais que um golpe um pouco maior que você talvez erre. Sabedoria também conta: ela reduz os PA e PM que um inimigo pode te tirar, e ficar travado fora do seu kit perde lutas. Mantenha seu elemento de dano, mas equilibre com sobreviver, e valorize alcance e PM pro jogo de posição.</p>

<h2>Os três que você sempre trava</h2>
<p>Não importa o modo, PA, PM e alcance são metas, não controles. Decida os limiares que seus feitiços precisam (digamos 11 PA, 6 PM, 4 de alcance) e trave. O otimizador então gasta cada ponto restante no que muda entre os modos, em vez de desperdiçar equipamento batendo num número de PA que você não pediu.</p>

<h2>Faça na ferramenta</h2>
<p>Faça um build por modo. Comece do seu set PvM, duplique, suba resistência e Sabedoria, abaixe um pouco o dano, e refaça o set, você tem uma variante de Koliseu em menos de um minuto. Depois jogue os dois no <a href="/choose_compare_sets/">comparador</a> pra ver exatamente o que você troca. Esse lado a lado é o jeito mais rápido de entender seu próprio build.</p>

<p><em>Escolha um modo e ajuste: <a href="/setup/">comece um build.</a></em></p>
''',
            },
            'de': {
                'title': "Builds für PvM, PvP und Kolosseum",
                'desc': "Derselbe Charakter braucht je nach Modus einen anderen Build: Dungeons farmen, Duelle oder Kolosseum. So gewichtest du jeden Modus, ohne neu zu bauen.",
                'lead': "Derselbe Charakter braucht einen anderen Build, je nachdem, ob du Dungeons farmst, dich duellierst oder im Kolosseum kämpfst. Gleiche Items, andere Prioritäten: so gewichtest du jeden Modus.",
                'body': '''
<h2>Warum ein Build nicht reicht</h2>
<p>Deine Ausrüstung ändert sich nicht, aber was du von ihr verlangst, schon. Ein PvM-Farmset will Monster löschen, bevor sie zählen; ein Kolosseum-Set will in Runde zehn noch stehen. Steck dieselben Items in beide und du bist überall mittelmäßig. Der Trick ist nicht, drei Sets zu besitzen, sondern dem Optimierer zu sagen, wofür <strong>dieses</strong> Set ist, und es als eigenen Build zu speichern.</p>

<h2>PvM: schnell töten, genug überleben</h2>
<p>Gegen Monster kennst du den Kampf meist, also kannst du auf Angriff setzen. Gewichte dein Element und Schlagkraft hoch, drück fixen und prozentualen Schaden, und behalte nur so viel Vita und Resistenz, wie du für den Dungeon brauchst, den du wirklich läufst. Niemand liest gegenüber deinen Build, also ist es oft richtig, Defensive für rohen Schaden zu opfern. Fixier deine AP, BP und Reichweite für deine Kombo, und lass das Tool alles andere in Schaden stecken.</p>

<h2>PvP und Kolosseum: Resistenz gewinnt Partien</h2>
<p>Jetzt versucht jemand aktiv, dir die Runde zu ruinieren. Fixe und prozentuale Resistenz springen an die Spitze deiner Gewichte: einen Burst zu überleben ist mehr wert als ein etwas größerer Treffer, den du vielleicht nicht landest. Weisheit zählt auch: Sie senkt, wie viel AP und BP ein Gegner dir abziehen kann, denn wenn dir dadurch deine wichtigsten Zauber fehlen, kann dich das den Kampf kosten. Behalte dein Schadenselement, aber wäge es gegen Überleben ab, und schätze Reichweite und BP fürs Positionsspiel.</p>

<h2>Die drei, die du immer fixierst</h2>
<p>Egal welcher Modus, AP, BP und Reichweite sind Ziele, keine Regler. Leg die Schwellen fest, die deine Zauber brauchen (sagen wir 11 AP, 6 BP, 4 Reichweite) und fixier sie. Der Optimierer gibt dann jeden übrigen Statpunkt für das aus, was sich zwischen den Modi ändert, statt Ausrüstung zu verschwenden, um eine AP-Zahl zu treffen, die du nie verlangt hast.</p>

<h2>Mach es im Tool</h2>
<p>Leg pro Modus einen Build an. Starte von deinem PvM-Set, dupliziere es, zieh Resistenz und Weisheit hoch, etwas Schaden runter, und schneider neu, du hast in unter einer Minute eine Kolosseum-Variante. Wirf dann beide in den <a href="/choose_compare_sets/">Vergleich</a>, um genau zu sehen, was du eintauschst. Dieses Nebeneinander ist der schnellste Weg, deinen eigenen Build zu verstehen.</p>

<p><em>Wähl einen Modus und stell ihn ein: <a href="/setup/">starte einen Build.</a></em></p>
''',
            },
            },
            'retro': {
                'en': {
                    'title': "Building for PvM and PvP",
                    'desc': "The same character needs a different build for farming dungeons or fighting other players. How to weight each one without rebuilding from scratch.",
                    'lead': "The same character needs a different build depending on whether you're farming dungeons or fighting other players. Same items, different priorities: here's how to weight each.",
                    'body': '''
<h2>Why one build isn't enough</h2>
<p>Your gear doesn't change, but what you ask of it does. A PvM farm set wants to delete monsters before they matter; a PvP set wants to still be standing on turn ten. Pour the same items into both and you'll be mediocre at each. The trick isn't owning several sets, it's telling the optimizer what <strong>this</strong> set is for and saving it as its own build.</p>

<h2>PvM: kill fast, survive enough</h2>
<p>Against monsters you usually know the fight, so you can lean into offense. Weight your element and % Damage high, push flat damage, and keep just enough vitality and resistance to clear the dungeon you actually run. No opponent is reading your build, so dumping defensive stats for raw damage is often correct. Lock your AP, MP and range to hit your spell combo, then let the tool pour everything else into killing power.</p>

<h2>PvP: resistance wins fights</h2>
<p>Now someone is actively trying to ruin your turn. Flat and percent resistance jump to the top of your weights: surviving a burst is worth more than a slightly bigger hit you might not land. Wisdom matters too: it cuts how much AP and MP an enemy can strip from you, and getting locked out of your kit loses fights. Keep your damage element, but balance it against staying alive, and value range and MP for the positioning game.</p>

<h2>The three you always lock</h2>
<p>Whatever the mode, AP, MP and range are targets, not sliders. Decide the breakpoints your spells need (say 11 AP, 6 MP, 4 range) and lock them. The optimizer then spends every remaining stat point on what changes between modes, instead of wasting gear hitting an AP number you never asked for.</p>

<h2>Do it in the tool</h2>
<p>Make one build per mode. Start from your PvM set, duplicate it, drag resistance and Wisdom up, drag a little damage down, and re-tailor, you've got a PvP variant in under a minute. Then throw both into the <a href="/choose_compare_sets/">comparison</a> to see exactly what you trade. That side-by-side is the fastest way to understand your own build.</p>

<p><em>Pick a mode and tune it: <a href="/setup/">start a build.</a></em></p>
''',
                },
                'fr': {
                    'title': "Optimiser son stuff pour le PvM et le PvP",
                    'desc': "Le même perso a besoin d'un build différent pour farmer du donjon ou affronter d'autres joueurs. Comment pondérer chacun sans tout refaire de zéro.",
                    'lead': "Le même perso a besoin d'un build différent selon que tu farmes du donjon ou que tu affrontes d'autres joueurs. Mêmes items, priorités différentes : voilà comment pondérer chacun.",
                    'body': '''
<h2>Pourquoi un seul build ne suffit pas</h2>
<p>Ton stuff ne change pas, mais ce que tu lui demandes, si. Un stuff de farm PvM veut effacer les monstres avant qu'ils comptent ; un stuff PvP veut être encore debout au tour dix. Mets les mêmes items dans les deux et tu seras moyen partout. L'astuce, c'est pas d'avoir plusieurs stuffs, c'est de dire à l'optimiseur à quoi sert <strong>ce</strong> stuff-là et de le sauvegarder comme build à part.</p>

<h2>PvM : tuer vite, survivre assez</h2>
<p>Contre les monstres tu connais souvent le combat, donc tu peux miser sur l'attaque. Pondère ton élément et le % de dommages haut, pousse les dommages fixes, et garde juste assez de vita et de résistance pour clean le donjon que tu fais vraiment. Personne ne lit ton build en face, donc sacrifier du défensif pour du dégât brut est souvent le bon choix. Verrouille tes PA, PM et portée pour sortir ton combo, puis laisse l'outil tout mettre dans la puissance de frappe.</p>

<h2>PvP : la résistance gagne les matchs</h2>
<p>Là, quelqu'un essaie activement de pourrir ton tour. La résistance fixe et en % grimpe en haut de tes poids : encaisser un burst vaut plus qu'un coup à peine plus gros que tu vas peut-être rater. La Sagesse compte aussi : elle réduit les PA et PM qu'un ennemi peut te retirer, et se faire lock hors de son kit, ça perd des combats. Garde ton élément de dégâts, mais équilibre-le avec la survie, et valorise la portée et les PM pour le jeu de placement.</p>

<h2>Les trois que tu verrouilles toujours</h2>
<p>Peu importe le mode, PA, PM et portée sont des objectifs, pas des curseurs. Décide les paliers dont tes sorts ont besoin (genre 11 PA, 6 PM, 4 de portée) et verrouille-les. L'optimiseur dépense alors chaque point de stat restant sur ce qui change entre les modes, au lieu de gaspiller du stuff à atteindre un nombre de PA que t'as pas demandé.</p>

<h2>Fais-le dans l'outil</h2>
<p>Crée un build par mode. Pars de ton stuff PvM, duplique-le, monte la résistance et la Sagesse, baisse un peu les dégâts, et retaille, t'as une variante PvP en moins d'une minute. Puis balance les deux dans le <a href="/choose_compare_sets/">comparateur</a> pour voir exactement ce que tu échanges. Ce côte-à-côte, c'est le moyen le plus rapide de comprendre ton propre build.</p>

<p><em>Choisis un mode et règle-le : <a href="/setup/">lance un build.</a></em></p>
''',
                },
                'es': {
                    'title': "Optimizar tu build para PvM y PvP",
                    'desc': "El mismo personaje necesita un build distinto para farmear mazmorras o enfrentarte a otros jugadores. Cómo ponderar cada uno sin rehacerlo todo de cero.",
                    'lead': "El mismo personaje necesita un build distinto según si farmeas mazmorras o te enfrentas a otros jugadores. Mismos objetos, prioridades distintas: aquí tienes cómo ponderar cada uno.",
                    'body': '''
<h2>Por qué un solo build no basta</h2>
<p>Tu equipo no cambia, pero lo que le pides sí. Un set de farmeo PvM quiere borrar a los monstruos antes de que importen; un set de PvP quiere seguir en pie en el turno diez. Mete los mismos objetos en ambos y serás mediocre en los dos. El truco no es tener varios sets, es decirle al optimizador para qué sirve <strong>este</strong> set y guardarlo como su propio build.</p>

<h2>PvM: matar rápido, sobrevivir lo justo</h2>
<p>Contra monstruos sueles conocer la pelea, así que puedes apostar por el ataque. Pondera tu elemento y el % de daños alto, sube el daño fijo, y guarda solo la vita y resistencia que necesites para limpiar la mazmorra que de verdad haces. Nadie lee tu build enfrente, así que sacrificar defensa por daño bruto suele ser lo correcto. Bloquea tus PA, PM y alcance para sacar tu combo, y deja que la herramienta lo meta todo en poder de daño.</p>

<h2>PvP: la resistencia gana partidas</h2>
<p>Ahora alguien intenta activamente arruinarte el turno. La resistencia fija y en % sube a lo más alto de tus pesos: aguantar un burst vale más que un golpe algo mayor que quizá falles. La Sabiduría también cuenta: reduce los PA y PM que un enemigo puede quitarte, y quedarte bloqueado fuera de tu kit pierde combates. Mantén tu elemento de daño, pero equilíbralo con sobrevivir, y valora el alcance y los PM para el juego de posición.</p>

<h2>Los tres que siempre bloqueas</h2>
<p>Da igual el modo, PA, PM y alcance son objetivos, no deslizadores. Decide los umbrales que tus hechizos necesitan (pongamos 11 PA, 6 PM, 4 de alcance) y bloquéalos. El optimizador gasta entonces cada punto restante en lo que cambia entre modos, en vez de malgastar equipo llegando a un número de PA que no pediste.</p>

<h2>Hazlo en la herramienta</h2>
<p>Haz un build por modo. Parte de tu set PvM, duplícalo, sube resistencia y Sabiduría, baja un poco el daño, y vuelve a crear el set, tienes una variante de PvP en menos de un minuto. Luego mete ambos en el <a href="/choose_compare_sets/">comparador</a> para ver exactamente qué cambias. Ese lado a lado es la forma más rápida de entender tu propio build.</p>

<p><em>Elige un modo y ajústalo: <a href="/setup/">empieza un build.</a></em></p>
''',
                },
                'pt': {
                    'title': "Otimizar seu build para PvM e PvP",
                    'desc': "O mesmo personagem precisa de um build diferente conforme você farma masmorra ou enfrenta outros jogadores. Veja como ponderar cada um sem refazer tudo do zero.",
                    'lead': "O mesmo personagem precisa de um build diferente conforme você farma masmorra ou enfrenta outros jogadores. Mesmos itens, prioridades diferentes: veja como ponderar cada um.",
                    'body': '''
<h2>Por que um build só não basta</h2>
<p>Seu equipamento não muda, mas o que você pede dele muda. Um set de farm PvM quer apagar os monstros antes que eles importem; um set de PvP quer continuar de pé no turno dez. Coloque os mesmos itens nos dois e você fica mediano em ambos. O truque não é ter vários sets, é dizer ao otimizador pra que serve <strong>este</strong> set e salvá-lo como um build próprio.</p>

<h2>PvM: matar rápido, sobreviver o suficiente</h2>
<p>Contra monstros você costuma conhecer a luta, então dá pra apostar no ataque. Pondere seu elemento e o % de dano alto, suba o dano fixo, e mantenha só a vita e resistência que precisa pra limpar a masmorra que você realmente faz. Ninguém lê seu build do outro lado, então sacrificar defesa por dano bruto costuma ser o certo. Trave seus PA, PM e alcance pra sair seu combo, e deixe a ferramenta jogar todo o resto em dano.</p>

<h2>PvP: resistência ganha partidas</h2>
<p>Agora alguém está tentando ativamente estragar seu turno. Resistência fixa e em % sobe pro topo dos seus pesos: aguentar um burst vale mais que um golpe um pouco maior que você talvez erre. Sabedoria também conta: ela reduz os PA e PM que um inimigo pode te tirar, e ficar travado fora do seu kit perde lutas. Mantenha seu elemento de dano, mas equilibre com sobreviver, e valorize alcance e PM pro jogo de posição.</p>

<h2>Os três que você sempre trava</h2>
<p>Não importa o modo, PA, PM e alcance são metas, não controles. Decida os limiares que seus feitiços precisam (digamos 11 PA, 6 PM, 4 de alcance) e trave. O otimizador então gasta cada ponto restante no que muda entre os modos, em vez de desperdiçar equipamento batendo num número de PA que você não pediu.</p>

<h2>Faça na ferramenta</h2>
<p>Faça um build por modo. Comece do seu set PvM, duplique, suba resistência e Sabedoria, abaixe um pouco o dano, e refaça o set, você tem uma variante de PvP em menos de um minuto. Depois jogue os dois no <a href="/choose_compare_sets/">comparador</a> pra ver exatamente o que você troca. Esse lado a lado é o jeito mais rápido de entender seu próprio build.</p>

<p><em>Escolha um modo e ajuste: <a href="/setup/">comece um build.</a></em></p>
''',
                },
                'de': {
                    'title': "Builds für PvM und PvP",
                    'desc': "Derselbe Charakter braucht je nach Modus einen anderen Build: Dungeons farmen oder gegen Spieler kämpfen. So gewichtest du jeden Modus, ohne neu zu bauen.",
                    'lead': "Derselbe Charakter braucht einen anderen Build, je nachdem, ob du Dungeons farmst oder gegen andere Spieler kämpfst. Gleiche Items, andere Prioritäten: so gewichtest du jeden Modus.",
                    'body': '''
<h2>Warum ein Build nicht reicht</h2>
<p>Deine Ausrüstung ändert sich nicht, aber was du von ihr verlangst, schon. Ein PvM-Farmset will Monster löschen, bevor sie zählen; ein PvP-Set will in Runde zehn noch stehen. Steck dieselben Items in beide und du bist überall mittelmäßig. Der Trick ist nicht, mehrere Sets zu besitzen, sondern dem Optimierer zu sagen, wofür <strong>dieses</strong> Set ist, und es als eigenen Build zu speichern.</p>

<h2>PvM: schnell töten, genug überleben</h2>
<p>Gegen Monster kennst du den Kampf meist, also kannst du auf Angriff setzen. Gewichte dein Element und % Schaden hoch, drück fixen Schaden, und behalte nur so viel Vita und Resistenz, wie du für den Dungeon brauchst, den du wirklich läufst. Niemand liest gegenüber deinen Build, also ist es oft richtig, Defensive für rohen Schaden zu opfern. Fixier deine AP, BP und Reichweite für deine Kombo, und lass das Tool alles andere in Schaden stecken.</p>

<h2>PvP: Resistenz gewinnt Partien</h2>
<p>Jetzt versucht jemand aktiv, dir die Runde zu ruinieren. Fixe und prozentuale Resistenz springen an die Spitze deiner Gewichte: einen Burst zu überleben ist mehr wert als ein etwas größerer Treffer, den du vielleicht nicht landest. Weisheit zählt auch: Sie senkt, wie viel AP und BP ein Gegner dir abziehen kann, denn wenn dir dadurch deine wichtigsten Zauber fehlen, kann dich das den Kampf kosten. Behalte dein Schadenselement, aber wäge es gegen Überleben ab, und schätze Reichweite und BP fürs Positionsspiel.</p>

<h2>Die drei, die du immer fixierst</h2>
<p>Egal welcher Modus, AP, BP und Reichweite sind Ziele, keine Regler. Leg die Schwellen fest, die deine Zauber brauchen (sagen wir 11 AP, 6 BP, 4 Reichweite) und fixier sie. Der Optimierer gibt dann jeden übrigen Statpunkt für das aus, was sich zwischen den Modi ändert, statt Ausrüstung zu verschwenden, um eine AP-Zahl zu treffen, die du nie verlangt hast.</p>

<h2>Mach es im Tool</h2>
<p>Leg pro Modus einen Build an. Starte von deinem PvM-Set, dupliziere es, zieh Resistenz und Weisheit hoch, etwas Schaden runter, und schneider neu, du hast in unter einer Minute eine PvP-Variante. Wirf dann beide in den <a href="/choose_compare_sets/">Vergleich</a>, um genau zu sehen, was du eintauschst. Dieses Nebeneinander ist der schnellste Weg, deinen eigenen Build zu verstehen.</p>

<p><em>Wähl einen Modus und stell ihn ein: <a href="/setup/">starte einen Build.</a></em></p>
''',
                },
            },
        },
    },

    # ------------------------------------------------------------------ #
    'reading-an-item': {
        'published': '2026-07-01',
        'i18n': {
            'en': {
                'title': "How to read a Dofus item (without getting fooled)",
                'desc': "Two items with the same headline stat can differ wildly once you read the fine print: rolls, conditions, set bonuses. Learn to size up gear like the tool does.",
                'lead': "Two items with the same headline stat can be wildly different once you read the fine print. Here's how to size up a piece of gear the way the optimizer does.",
                'body': '''
<h2>The stat lines (and their hidden range)</h2>
<p>Every item rolls its stats inside a min-max range. Two copies of the same belt aren't identical: one might be +40 intelligence, another +25. When you browse the <a href="/encyclopedia/">encyclopedia</a>, the numbers you see are the item's potential; the one you actually own depends on its roll. The tool optimizes on the item's stats, so a well-rolled piece is genuinely worth more than a bad one, worth checking before you buy.</p>

<h2>Conditions: why an item won't equip</h2>
<p>Plenty of gear comes with strings attached. Level requirements are obvious; the sneaky ones are stat conditions: "only if AP ≤ 11", a class restriction, or a trophy that limits the sets you can wear alongside it. These are exactly the rules the optimizer respects so it never hands you an illegal set. If a piece you wanted got skipped, a condition is usually why. (On Dofus Touch, for instance, some trophies cap how many set bonuses you can run at once.)</p>

<h2>Set bonuses: the stats you don't see on the item</h2>
<p>A set (panoply) gives extra stats once you wear two, three, four or more pieces of it. That bonus can be huge: sometimes a mediocre item earns its slot purely because it completes a set. The optimizer accounts for this automatically: it doesn't just add up individual items, it weighs the set bonuses you'd unlock by combining them. That's why it sometimes picks an item that looks weak on its own.</p>

<h2>Exos and overmage, at a glance</h2>
<p>An extra line beyond the item's normal stats (an exo) is a big deal, especially an exo AP or MP. The tool lets you declare whether you'll have exos rather than pinning them to a specific item, because you know best where they're cheap to mage on your server. Just tell it the truth, or it may hand you an AP-conditioned item that breaks once you add that exo.</p>

<h2>Let the tool do the reading</h2>
<p>You don't have to memorize any of this. Browse an item in the <a href="/encyclopedia/">encyclopedia</a> to see its full stat lines, conditions and set, and when you <a href="/setup/">build a set</a>, the solution page lays out every bonus and every condition for you.</p>

<p><em>See it on a real item: <a href="/encyclopedia/">open the encyclopedia.</a></em></p>
''',
            },
            'fr': {
                'title': "Comment lire un item Dofus (sans se faire avoir)",
                'desc': "Deux items avec la même stat en titre peuvent tout changer une fois lues les petites lignes : jets, conditions, bonus de panoplie. Apprends à jauger ton stuff.",
                'lead': "Deux items avec la même stat en titre peuvent être complètement différents une fois les petites lignes lues. Voilà comment jauger un équipement comme le fait l'optimiseur.",
                'body': '''
<h2>Les lignes de stats (et leur fourchette cachée)</h2>
<p>Chaque item tire ses stats dans une fourchette min-max. Deux exemplaires de la même ceinture ne sont pas identiques : l'un peut être +40 intelligence, l'autre +25. Quand tu parcours l'<a href="/encyclopedia/">encyclopédie</a>, les chiffres affichés sont le potentiel de l'item ; celui que tu possèdes dépend de son jet. L'outil optimise sur les stats de l'item, donc une pièce bien jetée vaut vraiment plus qu'une mauvaise, à vérifier avant d'acheter.</p>

<h2>Les conditions : pourquoi un item ne s'équipe pas</h2>
<p>Plein d'équipements ont des contraintes. Les conditions de niveau sont évidentes ; les sournoises sont les conditions de stats : "seulement si PA ≤ 11", une restriction de classe, ou un trophée qui limite les panoplies que tu peux porter avec lui. Ce sont exactement les règles que l'optimiseur respecte pour ne jamais te filer un stuff illégal. Si une pièce que tu voulais a été zappée, c'est en général à cause d'une condition. (Sur Dofus Touch, par exemple, certains trophées plafonnent le nombre de bonus de panoplie que tu peux cumuler.)</p>

<h2>Les bonus de panoplie : les stats que tu ne vois pas sur l'item</h2>
<p>Une panoplie donne des stats en plus dès que tu portes deux, trois, quatre pièces ou plus. Ce bonus peut être énorme : parfois un item médiocre mérite sa place juste parce qu'il complète une panoplie. L'optimiseur en tient compte tout seul : il n'additionne pas que les items individuels, il pondère les bonus de panoplie que tu débloquerais en les combinant. C'est pour ça qu'il choisit parfois un item qui a l'air faible tout seul.</p>

<h2>Exos et surmage, en un coup d'œil</h2>
<p>Une ligne en plus des stats normales de l'item (un exo) c'est gros, surtout un exo PA ou PM. L'outil te laisse déclarer si tu auras des exos plutôt que de les coller à un item précis, parce que tu sais mieux où c'est pas cher à maginer sur ton serveur. Dis-lui juste la vérité, sinon il peut te filer un item à condition de PA qui casse dès que tu ajoutes cet exo.</p>

<h2>Laisse l'outil lire à ta place</h2>
<p>T'as pas à mémoriser tout ça. Ouvre un item dans l'<a href="/encyclopedia/">encyclopédie</a> pour voir toutes ses lignes de stats, ses conditions et sa panoplie, et quand tu <a href="/setup/">construis un stuff</a>, la page de solution te détaille chaque bonus et chaque condition.</p>

<p><em>Vois-le sur un vrai item : <a href="/encyclopedia/">ouvre l'encyclopédie.</a></em></p>
''',
            },
            'es': {
                'title': "Cómo leer un objeto de Dofus (sin que te engañen)",
                'desc': "Dos objetos con la misma característica en el titular pueden ser muy distintos al leer la letra pequeña: tiradas, condiciones, bonus. Aprende a evaluarlos.",
                'lead': "Dos objetos con la misma característica en el titular pueden ser totalmente distintos al leer la letra pequeña. Aquí tienes cómo evaluar un equipo como lo hace el optimizador.",
                'body': '''
<h2>Las líneas de características (y su rango oculto)</h2>
<p>Cada objeto tira sus características dentro de un rango mín-máx. Dos copias del mismo cinturón no son idénticas: una puede ser +40 inteligencia y otra +25. Cuando navegas por la <a href="/encyclopedia/">enciclopedia</a>, los números que ves son el potencial del objeto; el que tienes depende de su tirada. La herramienta optimiza sobre las características del objeto, así que una pieza bien tirada vale de verdad más que una mala, conviene mirarlo antes de comprar.</p>

<h2>Las condiciones: por qué un objeto no se equipa</h2>
<p>Mucho equipo viene con condiciones. Las de nivel son obvias; las traicioneras son las de característica: "solo si PA ≤ 11", una restricción de clase, o un trofeo que limita los sets que puedes llevar junto a él. Son justo las reglas que el optimizador respeta para no darte nunca un set ilegal. Si una pieza que querías quedó descartada, suele ser por una condición. (En Dofus Touch, por ejemplo, algunos trofeos limitan cuántos bonus de set puedes llevar a la vez.)</p>

<h2>Bonus de set: las características que no ves en el objeto</h2>
<p>Un set da características extra en cuanto llevas dos, tres, cuatro piezas o más. Ese bonus puede ser enorme: a veces un objeto mediocre se gana su ranura solo porque completa un set. El optimizador lo tiene en cuenta solo: no suma únicamente los objetos individuales, sino que pondera los bonus de set que desbloquearías al combinarlos. Por eso a veces elige un objeto que parece flojo por sí solo.</p>

<h2>Exos y sobreforja, de un vistazo</h2>
<p>Una línea de más sobre las características normales del objeto (un exo) es importante, sobre todo un exo PA o PM. La herramienta te deja declarar si tendrás exos en vez de fijarlos a un objeto concreto, porque tú sabes mejor dónde es barato forjarlos en tu servidor. Dile la verdad, o puede darte un objeto con condición de PA que se rompe en cuanto añades ese exo.</p>

<h2>Deja que la herramienta lea por ti</h2>
<p>No tienes que memorizar nada de esto. Abre un objeto en la <a href="/encyclopedia/">enciclopedia</a> para ver todas sus líneas de características, condiciones y set, y cuando <a href="/setup/">montas un set</a>, la página de solución te detalla cada bonus y cada condición.</p>

<p><em>Míralo en un objeto real: <a href="/encyclopedia/">abre la enciclopedia.</a></em></p>
''',
            },
            'pt': {
                'title': "Como ler um item de Dofus (sem cair em pegadinha)",
                'desc': "Dois itens com o mesmo atributo no título podem ser bem diferentes ao ler as letras miúdas: rolagens, condições, bônus. Aprenda a avaliar seu equipamento.",
                'lead': "Dois itens com o mesmo atributo no título podem ser totalmente diferentes depois de ler as letras miúdas. Veja como avaliar um equipamento como o otimizador faz.",
                'body': '''
<h2>As linhas de atributos (e seu intervalo escondido)</h2>
<p>Todo item rola seus atributos dentro de um intervalo mín-máx. Duas cópias do mesmo cinto não são idênticas: uma pode ser +40 inteligência e outra +25. Quando você navega na <a href="/encyclopedia/">enciclopédia</a>, os números que aparecem são o potencial do item; o que você tem depende da rolagem dele. A ferramenta otimiza sobre os atributos do item, então uma peça bem rolada vale mesmo mais que uma ruim, vale conferir antes de comprar.</p>

<h2>Condições: por que um item não equipa</h2>
<p>Muito equipamento vem com amarras. As de nível são óbvias; as traiçoeiras são as de atributo: "só se PA ≤ 11", uma restrição de classe, ou um troféu que limita os conjuntos que você pode usar junto com ele. São exatamente as regras que o otimizador respeita pra nunca te dar um set ilegal. Se uma peça que você queria foi pulada, normalmente é por causa de uma condição. (No Dofus Touch, por exemplo, alguns troféus limitam quantos bônus de conjunto você pode usar de uma vez.)</p>

<h2>Bônus de conjunto: os atributos que você não vê no item</h2>
<p>Um conjunto dá atributos extras assim que você usa duas, três, quatro peças ou mais. Esse bônus pode ser enorme: às vezes um item mediano ganha o lugar só porque completa um conjunto. O otimizador considera isso sozinho: ele não soma só os itens individuais, ele pondera os bônus de conjunto que você desbloquearia ao combiná-los. É por isso que ele às vezes escolhe um item que parece fraco sozinho.</p>

<h2>Exos e sobreforja, num relance</h2>
<p>Uma linha além dos atributos normais do item (um exo) é importante, ainda mais um exo PA ou PM. A ferramenta deixa você declarar se vai ter exos em vez de prendê-los a um item específico, porque você sabe melhor onde é barato forjar no seu servidor. Só fale a verdade, ou ela pode te dar um item com condição de PA que quebra assim que você adiciona esse exo.</p>

<h2>Deixe a ferramenta ler por você</h2>
<p>Você não precisa decorar nada disso. Abra um item na <a href="/encyclopedia/">enciclopédia</a> pra ver todas as linhas de atributos, condições e conjunto, e quando você <a href="/setup/">monta um set</a>, a página de solução detalha cada bônus e cada condição.</p>

<p><em>Veja num item real: <a href="/encyclopedia/">abra a enciclopédia.</a></em></p>
''',
            },
            'de': {
                'title': "Wie man ein Dofus-Item liest (ohne reinzufallen)",
                'desc': "Zwei Items mit demselben Wert in der Überschrift können völlig verschieden sein, sobald man das Kleingedruckte liest: Würfe, Bedingungen, Set-Boni.",
                'lead': "Zwei Items mit demselben Wert in der Überschrift können völlig verschieden sein, sobald man das Kleingedruckte liest. So schätzt du ein Ausrüstungsteil ein, wie es der Optimierer tut.",
                'body': '''
<h2>Die Wertzeilen (und ihre versteckte Spanne)</h2>
<p>Jedes Item würfelt seine Werte innerhalb einer Min-Max-Spanne. Zwei Exemplare desselben Gürtels sind nicht identisch: das eine ist vielleicht +40 Intelligenz, das andere +25. Wenn du die <a href="/encyclopedia/">Enzyklopädie</a> durchstöberst, sind die angezeigten Zahlen das Potenzial des Items; das, das du besitzt, hängt von seinem Wurf ab. Das Tool optimiert auf die Werte des Items, also ist ein gut gewürfeltes Teil wirklich mehr wert als ein schlechtes, vor dem Kauf einen Blick wert.</p>

<h2>Bedingungen: warum sich ein Item nicht anlegen lässt</h2>
<p>Viel Ausrüstung hat Auflagen. Stufenbedingungen sind offensichtlich; die heimtückischen sind Wertbedingungen: "nur wenn AP ≤ 11", eine Klassenbeschränkung, oder eine Trophäe, neben der du nur begrenzt Sets tragen kannst. Genau diese Regeln befolgt der Optimierer, damit er dir nie ein illegales Set gibt. Wenn ein Teil, das du wolltest, übersprungen wurde, liegt es meist an einer Bedingung. (Auf Dofus Touch deckeln manche Trophäen zum Beispiel, wie viele Set-Boni du gleichzeitig fahren kannst.)</p>

<h2>Set-Boni: die Werte, die du nicht am Item siehst</h2>
<p>Ein Set gibt zusätzliche Werte, sobald du zwei, drei, vier oder mehr Teile davon trägst. Dieser Bonus kann riesig sein: manchmal verdient sich ein mittelmäßiges Item seinen Platz nur, weil es ein Set vervollständigt. Der Optimierer berücksichtigt das automatisch: Er addiert nicht nur einzelne Items, sondern gewichtet die Set-Boni, die du durchs Kombinieren freischalten würdest. Deshalb wählt er manchmal ein Item, das für sich allein schwach aussieht.</p>

<h2>Exos und Übermagie, auf einen Blick</h2>
<p>Eine zusätzliche Zeile über den normalen Werten des Items (ein Exo) ist eine große Sache, besonders ein Exo-AP oder -BP. Das Tool lässt dich angeben, ob du Exos haben wirst, statt sie an ein bestimmtes Item zu binden, weil du am besten weißt, wo sie auf deinem Server billig zu magen sind. Sag ihm einfach die Wahrheit, sonst gibt es dir vielleicht ein AP-bedingtes Item, das kaputtgeht, sobald du dieses Exo hinzufügst.</p>

<h2>Lass das Tool lesen</h2>
<p>Du musst dir nichts davon merken. Öffne ein Item in der <a href="/encyclopedia/">Enzyklopädie</a>, um alle Wertzeilen, Bedingungen und das Set zu sehen, und wenn du <a href="/setup/">ein Set baust</a>, legt dir die Lösungsseite jeden Bonus und jede Bedingung offen.</p>

<p><em>Sieh es an einem echten Item: <a href="/encyclopedia/">öffne die Enzyklopädie.</a></em></p>
''',
            },
        },
    },

    # ------------------------------------------------------------------ #
    'mono-vs-multi-element': {
        'published': '2026-07-01',
        'i18n': {
            'en': {
                'title': "Mono-element or multi-element? Pick one and hit harder",
                'desc': "Spreading damage across two elements feels safe, but usually hits softer than committing to one. Why mono almost always wins, and the few times it doesn't.",
                'lead': "Spreading your damage across two elements feels safe, but it usually hits softer than committing to one. Here's why focusing pays off, and when it doesn't.",
                'body': '''
<h2>Why one element usually wins</h2>
<p>Your damage scales with the element you commit to: the characteristic behind it (Strength for earth, Intelligence for fire, Agility for air, Chance for water) and the gear that pushes that element. Split your gear across two elements and every point only helps half your hits; pour it all into one and every point counts every time. Concentration compounds: a focused mono-element set almost always out-damages a smeared two-element one of the same level.</p>

<h2>It's really just your sliders</h2>
<p>In the tool, mono-vs-multi isn't a separate setting: it's how you weight your elements. Crank one element and its characteristic, leave the others low, and the optimizer builds you a focused hitter. Weight two elements equally and it'll happily split your gear between them. So if your build came out spread when you wanted focused, your weights are the place to look.</p>

<h2>When multi-element is actually right</h2>
<p>It's not always wrong. A few cases genuinely want two elements:</p>
<ul>
<li>Spells that hit in two elements, or a kit that mixes them, your damage really does scale on both.</li>
<li>A set bonus or a key item that pushes a second element for free, so taking it costs you nothing.</li>
<li>Utility over raw damage: a secondary element for a specific spell's effect rather than its hit.</li>
</ul>
<p>Outside those, splitting is usually just leaving damage on the table.</p>

<h2>Pick the element your spells love</h2>
<p>Choose the element your main damage spells scale on (check them on the spells page if you're not sure) and weight that one and its characteristic high. Let the optimizer do the rest. One clean element beats two half-hearted ones nearly every time.</p>

<p><em>Try both and compare: <a href="/setup/">build a set</a> and see the damage for yourself.</em></p>
''',
            },
            'fr': {
                'title': "Mono ou multi-élément ? Choisis-en un et tape plus fort",
                'desc': "Répartir tes dégâts sur deux éléments rassure, mais tape moins fort que tout miser sur un. Pourquoi le mono gagne presque toujours, et les rares exceptions.",
                'lead': "Répartir tes dégâts sur deux éléments rassure, mais ça tape souvent moins fort que de tout miser sur un seul. Voilà pourquoi se concentrer paie, et quand ça ne paie pas.",
                'body': '''
<h2>Pourquoi un seul élément gagne d'habitude</h2>
<p>Tes dégâts scalent avec l'élément que tu choisis : la caractéristique derrière (Force pour la terre, Intelligence pour le feu, Agilité pour l'air, Chance pour l'eau) et le stuff qui pousse cet élément. Répartis ton stuff sur deux éléments et chaque point n'aide que la moitié de tes coups ; mets tout sur un seul et chaque point compte à chaque fois. La concentration se cumule : un stuff mono-élément concentré tape presque toujours plus fort qu'un stuff bi-élément dilué du même niveau.</p>

<h2>En vrai, c'est juste tes curseurs</h2>
<p>Dans l'outil, le mono-vs-multi n'est pas un réglage à part : c'est la façon dont tu pondères tes éléments. Monte un élément et sa caractéristique, laisse les autres bas, et l'optimiseur te construit un frappeur concentré. Pondère deux éléments à égalité et il répartira ton stuff entre les deux sans souci. Donc si ton build est sorti dilué alors que tu le voulais concentré, c'est tes poids qu'il faut regarder.</p>

<h2>Quand le multi-élément a vraiment du sens</h2>
<p>C'est pas toujours un tort. Quelques cas veulent vraiment deux éléments :</p>
<ul>
<li>Des sorts qui tapent en deux éléments, ou un kit qui les mélange, tes dégâts scalent vraiment sur les deux.</li>
<li>Un bonus de panoplie ou un item clé qui pousse un second élément gratuitement, donc le prendre ne te coûte rien.</li>
<li>L'utilité plutôt que le dégât brut : un second élément pour l'effet d'un sort précis, pas pour son coup.</li>
</ul>
<p>En dehors de ça, répartir, c'est en général laisser du dégât sur la table.</p>

<h2>Choisis l'élément que tes sorts préfèrent</h2>
<p>Prends l'élément sur lequel scalent tes sorts de dégâts principaux (vérifie-les sur la page des sorts si tu hésites) et pondère celui-là et sa caractéristique haut. Laisse l'optimiseur faire le reste. Un élément propre bat deux éléments à moitié presque à chaque fois.</p>

<p><em>Teste les deux et compare : <a href="/setup/">construis un stuff</a> et regarde les dégâts toi-même.</em></p>
''',
            },
            'es': {
                'title': "¿Monoelemento o multielemento? Elige uno y pega más fuerte",
                'desc': "Repartir tu daño en dos elementos da seguridad, pero pega más flojo que apostar por uno. Por qué el mono casi siempre gana, y las pocas veces que no.",
                'lead': "Repartir tu daño entre dos elementos da sensación de seguridad, pero suele pegar más flojo que apostar por uno solo. Aquí tienes por qué concentrarse compensa, y cuándo no.",
                'body': '''
<h2>Por qué un solo elemento suele ganar</h2>
<p>Tu daño escala con el elemento que eliges: la característica detrás (Fuerza para tierra, Inteligencia para fuego, Agilidad para aire, Suerte para agua) y el equipo que empuja ese elemento. Reparte tu equipo entre dos elementos y cada punto solo ayuda a la mitad de tus golpes; mételo todo en uno y cada punto cuenta siempre. La concentración se acumula: un set monoelemento concentrado casi siempre pega más que uno bielemento diluido del mismo nivel.</p>

<h2>En realidad son tus deslizadores</h2>
<p>En la herramienta, mono-vs-multi no es un ajuste aparte: es cómo ponderas tus elementos. Sube un elemento y su característica, deja los demás bajos, y el optimizador te monta un pegador concentrado. Pondera dos elementos por igual y repartirá tu equipo entre ambos sin problema. Así que si tu build salió repartido cuando lo querías concentrado, mira tus pesos.</p>

<h2>Cuándo el multielemento sí tiene sentido</h2>
<p>No siempre está mal. Algunos casos quieren de verdad dos elementos:</p>
<ul>
<li>Hechizos que pegan en dos elementos, o un kit que los mezcla, tu daño escala de verdad en ambos.</li>
<li>Un bonus de set o un objeto clave que empuja un segundo elemento gratis, así que cogerlo no te cuesta nada.</li>
<li>Utilidad antes que daño bruto: un segundo elemento por el efecto de un hechizo concreto, no por su golpe.</li>
</ul>
<p>Fuera de eso, repartir suele ser dejar daño sin aprovechar.</p>

<h2>Elige el elemento que aman tus hechizos</h2>
<p>Coge el elemento con el que escalan tus hechizos de daño principales (míralos en la página de hechizos si dudas) y pondera ese y su característica alto. Deja que el optimizador haga el resto. Un elemento limpio gana a dos a medias casi siempre.</p>

<p><em>Prueba ambos y compara: <a href="/setup/">monta un set</a> y mira el daño tú mismo.</em></p>
''',
            },
            'pt': {
                'title': "Mono ou multi-elemento? Escolha um e bata mais forte",
                'desc': "Espalhar seu dano em dois elementos passa segurança, mas costuma bater mais fraco que apostar em um só. Por que o mono quase sempre ganha, e as exceções.",
                'lead': "Espalhar seu dano em dois elementos passa segurança, mas costuma bater mais fraco do que apostar em um só. Veja por que se concentrar compensa, e quando não.",
                'body': '''
<h2>Por que um só elemento costuma ganhar</h2>
<p>Seu dano escala com o elemento que você escolhe: a característica por trás (Força para terra, Inteligência para fogo, Agilidade para ar, Sorte para água) e o equipamento que empurra esse elemento. Espalhe seu equipamento entre dois elementos e cada ponto só ajuda metade dos seus golpes; jogue tudo em um e cada ponto conta sempre. A concentração acumula: um set mono-elemento concentrado quase sempre bate mais que um bi-elemento diluído do mesmo nível.</p>

<h2>Na real, são seus controles</h2>
<p>Na ferramenta, mono-vs-multi não é um ajuste à parte: é como você pondera seus elementos. Suba um elemento e sua característica, deixe os outros baixos, e o otimizador monta um batedor concentrado. Pondere dois elementos igual e ele espalha seu equipamento entre os dois numa boa. Então se seu build saiu espalhado quando você queria concentrado, olhe seus pesos.</p>

<h2>Quando o multi-elemento faz sentido mesmo</h2>
<p>Nem sempre é errado. Alguns casos querem de verdade dois elementos:</p>
<ul>
<li>Feitiços que batem em dois elementos, ou um kit que os mistura, seu dano escala de verdade nos dois.</li>
<li>Um bônus de conjunto ou um item-chave que empurra um segundo elemento de graça, então pegar não te custa nada.</li>
<li>Utilidade em vez de dano bruto: um segundo elemento pelo efeito de um feitiço específico, não pelo golpe.</li>
</ul>
<p>Fora isso, espalhar costuma ser deixar dano na mesa.</p>

<h2>Escolha o elemento que seus feitiços amam</h2>
<p>Pegue o elemento com que seus feitiços de dano principais escalam (confira na página de feitiços se tiver dúvida) e pondere ele e sua característica alto. Deixe o otimizador fazer o resto. Um elemento limpo ganha de dois pela metade quase sempre.</p>

<p><em>Teste os dois e compare: <a href="/setup/">monte um set</a> e veja o dano você mesmo.</em></p>
''',
            },
            'de': {
                'title': "Mono oder Multi-Element? Nimm eins und hau härter zu",
                'desc': "Den Schaden auf zwei Elemente zu verteilen fühlt sich sicher an, haut aber weicher zu als eins zu wählen. Warum Mono fast immer gewinnt, und die Ausnahmen.",
                'lead': "Den Schaden auf zwei Elemente zu verteilen fühlt sich sicher an, haut aber meist weicher zu als sich auf eins festzulegen. Hier ist, warum Fokus sich lohnt, und wann nicht.",
                'body': '''
<h2>Warum ein Element meist gewinnt</h2>
<p>Dein Schaden skaliert mit dem Element, auf das du dich festlegst: dem Wert dahinter (Stärke für Erde, Intelligenz für Feuer, Flinkheit für Luft, Glück für Wasser) und der Ausrüstung, die dieses Element pusht. Verteil deine Ausrüstung auf zwei Elemente, und jeder Punkt hilft nur der Hälfte deiner Treffer; steck alles in eins, und jeder Punkt zählt jedes Mal. Fokus summiert sich: Ein konzentriertes Mono-Element-Set macht fast immer mehr Schaden als ein verwässertes Zwei-Element-Set derselben Stufe.</p>

<h2>Es sind eigentlich nur deine Regler</h2>
<p>Im Tool ist Mono-vs-Multi keine eigene Einstellung: es ist, wie du deine Elemente gewichtest. Dreh ein Element und seinen Wert hoch, lass die anderen niedrig, und der Optimierer baut dir einen fokussierten Schläger. Gewichte zwei Elemente gleich, und er verteilt deine Ausrüstung gern auf beide. Wenn dein Build also verstreut rauskam, obwohl du Fokus wolltest, schau bei deinen Gewichten.</p>

<h2>Wann Multi-Element wirklich richtig ist</h2>
<p>Es ist nicht immer falsch. Ein paar Fälle wollen echt zwei Elemente:</p>
<ul>
<li>Zauber, die in zwei Elementen treffen, oder ein Kit, das sie mischt, dein Schaden skaliert wirklich auf beiden.</li>
<li>Ein Set-Bonus oder ein Schlüssel-Item, das ein zweites Element gratis mitbringt, sodass es dich nichts kostet.</li>
<li>Nutzen statt rohem Schaden: ein zweites Element für den Effekt eines bestimmten Zaubers, nicht für seinen Treffer.</li>
</ul>
<p>Außerhalb davon lässt Verteilen meist Schaden liegen.</p>

<h2>Wähl das Element, das deine Zauber lieben</h2>
<p>Nimm das Element, auf dem deine Hauptschadenszauber skalieren (schau sie auf der Zauberseite an, wenn du unsicher bist) und gewichte dieses und seinen Wert hoch. Den Rest macht der Optimierer. Ein sauberes Element schlägt zwei halbe fast jedes Mal.</p>

<p><em>Probier beide und vergleiche: <a href="/setup/">bau ein Set</a> und sieh dir den Schaden selbst an.</em></p>
''',
            },
        },
    },

    # ------------------------------------------------------------------ #
    'gearing-up': {
        'published': '2026-07-01',
        'i18n': {
            'en': {
                'title': "You've got the build: now how do you get the gear?",
                'desc': "The optimizer hands you a perfect set, then reality hits: you own none of it. How to get each item (drop, craft, or buy) and where to start.",
                'lead': "The optimizer hands you a perfect set, then reality hits: you don't own a single piece. Here's how to actually get the gear, without going broke.",
                'body': '''
<h2>Three ways to get any item</h2>
<p>Every piece in your build comes from one of three places: a monster drops it, someone crafts it, or you buy it off the market. Most items can be gotten more than one way, and the cheapest route changes from server to server. The trick is knowing which fight to run, which profession to level, or when to just pay up.</p>

<h2>Dropping it yourself</h2>
<p>Many pieces drop from a specific monster or dungeon boss; the in-game encyclopedia lists exactly where. Farming the drop is "free" but costs time, and drop rates can be brutal, so weight your Prospecting if you're going to grind. Dungeon runs in a group are usually the fastest way to chase a boss-locked piece.</p>

<h2>Crafting it</h2>
<p>Many sets are crafted, not dropped. The recipe lists the resources and the profession level you need; the Fashionista shows the recipe right on the item. Crafting is often cheaper than buying the finished item (you pay in resources and a maged exo or two instead of the full market price) but it means leveling the right profession or finding a guildmate who has.</p>

<h2>Just buying it</h2>
<p>Sometimes your time is worth more than the kamas. The market is the fast lane: search the item, compare prices, and buy. Prices swing with supply, so a piece that's overpriced today might be cheap next week. If a build piece is bleeding your purse, forbid it in the tool and re-run: the next-best item is often a fraction of the cost for almost the same result.</p>

<h2>Prioritize, don't bankrupt yourself</h2>
<p>You don't need the full set on day one. Slot in the cheap pieces first, lock the ones you own, and let the optimizer fill the rest with what you can afford right now. Upgrade piece by piece as your kamas grow. A "good enough" set you actually wear beats a perfect one you can't afford.</p>

<p><em>See an item's stats and recipe: <a href="/encyclopedia/">browse the encyclopedia.</a></em></p>
''',
            },
            'fr': {
                'title': "T'as le build : maintenant, comment choper le stuff ?",
                'desc': "L'optimiseur te sort un stuff parfait, puis la réalité te rattrape : t'as pas une pièce. Comment obtenir chaque item (drop, craft ou achat) et par où commencer.",
                'lead': "L'optimiseur te sort un stuff parfait, puis la réalité te rattrape : t'as pas une seule pièce. Voilà comment choper le stuff pour de vrai, sans te ruiner.",
                'body': '''
<h2>Trois façons d'avoir n'importe quel item</h2>
<p>Chaque pièce de ton build vient d'un de ces trois endroits : un monstre la drop, quelqu'un la craft, ou tu l'achètes au marché. La plupart des items s'obtiennent de plusieurs façons, et la route la moins chère change d'un serveur à l'autre. L'astuce, c'est de savoir quel combat lancer, quel métier monter, ou quand juste sortir les kamas.</p>

<h2>La dropper toi-même</h2>
<p>Beaucoup de pièces droppent d'un monstre précis ou d'un boss de donjon ; l'encyclopédie en jeu indique exactement où. Farmer le drop est "gratuit" mais coûte du temps, et les taux de drop peuvent être violents, donc pondère ta Prospection si tu comptes grind. Les donjons en groupe sont souvent le plus rapide pour une pièce bloquée derrière un boss.</p>

<h2>La crafter</h2>
<p>Beaucoup de panoplies se craftent plutôt qu'elles ne droppent. La recette liste les ressources et le niveau de métier requis ; Dofus Fashionista t'affiche la recette directement sur l'item. Crafter revient souvent moins cher qu'acheter l'item fini (tu paies en ressources et un exo ou deux à maginer au lieu du prix plein du marché) mais ça implique de monter le bon métier ou de trouver un membre de guilde qui l'a.</p>

<h2>Juste l'acheter</h2>
<p>Parfois ton temps vaut plus que les kamas. Le marché (HDV) c'est la voie rapide : tu cherches l'item, tu compares les prix, tu achètes. Les prix bougent avec l'offre, donc une pièce hors de prix aujourd'hui peut être bradée la semaine prochaine. Si une pièce du build saigne ta bourse, interdis-la dans l'outil et relance : l'item suivant coûte souvent une fraction du prix pour presque le même résultat.</p>

<h2>Priorise, ne te ruine pas</h2>
<p>T'as pas besoin de la panoplie complète dès le premier jour. Mets les pièces pas chères d'abord, verrouille celles que t'as, et laisse l'optimiseur remplir le reste avec ce que tu peux te payer maintenant. Améliore pièce par pièce au fur et à mesure que tes kamas montent. Un stuff "suffisant" que tu portes vraiment bat un stuff parfait que tu peux pas t'offrir.</p>

<p><em>Vois les stats et la recette d'un item : <a href="/encyclopedia/">parcours l'encyclopédie.</a></em></p>
''',
            },
            'es': {
                'title': "Ya tienes el build: ¿y ahora cómo consigues el equipo?",
                'desc': "El optimizador te da un set perfecto, y llega la realidad: no tienes ni una pieza. Cómo conseguir cada objeto (dropear, fabricar o comprar) y por dónde empezar.",
                'lead': "El optimizador te da un set perfecto, y entonces llega la realidad: no tienes ni una pieza. Aquí tienes cómo conseguir el equipo de verdad, sin arruinarte.",
                'body': '''
<h2>Tres formas de conseguir cualquier objeto</h2>
<p>Cada pieza de tu build viene de uno de tres sitios: la dropea un monstruo, alguien la fabrica, o la compras en el mercado. La mayoría de los objetos se consiguen de varias formas, y la ruta más barata cambia de un servidor a otro. El truco es saber qué pelea hacer, qué profesión subir, o cuándo simplemente pagar.</p>

<h2>Dropearla tú mismo</h2>
<p>Muchas piezas dropean de un monstruo concreto o un jefe de mazmorra; la enciclopedia del juego indica exactamente dónde. Farmear el drop es "gratis" pero cuesta tiempo, y las tasas de drop pueden ser brutales, así que pondera tu Prospección si vas a grindear. Las mazmorras en grupo suelen ser lo más rápido para una pieza bloqueada tras un jefe.</p>

<h2>Fabricarla</h2>
<p>Muchos sets se fabrican en vez de dropearse. La receta lista los recursos y el nivel de profesión que necesitas; Dofus Fashionista te muestra la receta en el propio objeto. Fabricar suele salir más barato que comprar el objeto terminado (pagas en recursos y un exo o dos forjados en vez del precio completo del mercado) pero implica subir la profesión adecuada o encontrar a alguien del gremio que la tenga.</p>

<h2>Simplemente comprarla</h2>
<p>A veces tu tiempo vale más que los kamas. El mercado (HDV) es la vía rápida: busca el objeto, compara precios y compra. Los precios oscilan con la oferta, así que una pieza carísima hoy puede estar barata la semana que viene. Si una pieza del build te desangra la bolsa, prohíbela en la herramienta y vuelve a lanzar: el siguiente objeto suele costar una fracción por casi el mismo resultado.</p>

<h2>Prioriza, no te arruines</h2>
<p>No necesitas el set completo el primer día. Mete las piezas baratas primero, asegura las que tengas, y deja que el optimizador rellene el resto con lo que te puedas permitir ahora. Mejora pieza a pieza según suban tus kamas. Un set "suficiente" que de verdad llevas gana a uno perfecto que no puedes pagar.</p>

<p><em>Mira las características y la receta de un objeto: <a href="/encyclopedia/">explora la enciclopedia.</a></em></p>
''',
            },
            'pt': {
                'title': "Você tem o build: e agora, como conseguir o equipamento?",
                'desc': "O otimizador te dá um set perfeito, e aí bate a realidade: você não tem uma peça. Como conseguir cada item (dropar, fabricar ou comprar) e por onde começar.",
                'lead': "O otimizador te dá um set perfeito, e aí bate a realidade: você não tem uma peça sequer. Veja como conseguir o equipamento de verdade, sem gastar todos os seus kamas.",
                'body': '''
<h2>Três jeitos de conseguir qualquer item</h2>
<p>Cada peça do seu build vem de um de três lugares: um monstro dropa, alguém fabrica, ou você compra no mercado. A maioria dos itens dá pra conseguir de mais de um jeito, e a rota mais barata muda de servidor pra servidor. O truque é saber qual luta fazer, qual profissão subir, ou quando simplesmente pagar.</p>

<h2>Dropar você mesmo</h2>
<p>Muitas peças dropam de um monstro específico ou de um chefe de masmorra; a enciclopédia do jogo mostra exatamente onde. Farmar o drop é "de graça" mas custa tempo, e as taxas de drop podem ser brutais, então pondere sua Prospecção se for grindar. Masmorras em grupo costumam ser o mais rápido pra uma peça travada atrás de um chefe.</p>

<h2>Fabricar</h2>
<p>Muitos conjuntos são fabricados em vez de dropados. A receita lista os recursos e o nível de profissão necessários; o Fashionista mostra a receita no próprio item. Fabricar costuma sair mais barato que comprar o item pronto (você paga em recursos e um exo ou dois forjados em vez do preço cheio do mercado) mas implica subir a profissão certa ou achar alguém da guilda que tenha.</p>

<h2>Só comprar</h2>
<p>Às vezes seu tempo vale mais que os kamas. O mercado (HDV) é a via rápida: procura o item, compara preços e compra. Os preços oscilam com a oferta, então uma peça caríssima hoje pode estar barata semana que vem. Se uma peça do build está sangrando sua bolsa, proíba ela na ferramenta e rode de novo: o próximo item costuma custar uma fração pelo quase mesmo resultado.</p>

<h2>Priorize as peças sem gastar todos os seus kamas</h2>
<p>Você não precisa do set completo no primeiro dia. Coloque as peças baratas primeiro, trave as que você tem, e deixe o otimizador preencher o resto com o que dá pra pagar agora. Melhore peça por peça conforme seus kamas sobem. Um set "bom o bastante" que você realmente usa ganha de um perfeito que você não pode pagar.</p>

<p><em>Veja as estatísticas e a receita de um item: <a href="/encyclopedia/">explore a enciclopédia.</a></em></p>
''',
            },
            'de': {
                'title': "Du hast den Build: aber wie kommst du an die Ausrüstung?",
                'desc': "Der Optimierer gibt dir ein perfektes Set, dann die Realität: Du besitzt kein Teil. So bekommst du jedes Item (droppen, herstellen, kaufen) und wo du anfängst.",
                'lead': "Der Optimierer gibt dir ein perfektes Set, dann kommt die Realität: Du besitzt kein einziges Teil. So kommst du wirklich an die Ausrüstung, ohne pleitezugehen.",
                'body': '''
<h2>Drei Wege zu jedem Item</h2>
<p>Jedes Teil deines Builds kommt aus einer von drei Quellen: ein Monster droppt es, jemand stellt es her, oder du kaufst es auf dem Markt. Die meisten Items bekommst du auf mehr als einem Weg, und die günstigste Route ändert sich von Server zu Server. Der Trick ist zu wissen, welchen Kampf du läufst, welchen Beruf du levelst, oder wann du einfach zahlst.</p>

<h2>Selbst droppen</h2>
<p>Viele Teile droppen von einem bestimmten Monster oder einem Dungeon-Boss; die Ingame-Enzyklopädie zeigt genau, wo. Den Drop zu farmen ist "gratis", kostet aber Zeit, und die Drop-Raten können brutal sein, also gewichte deine Prospektion, wenn du grinden willst. Dungeon-Läufe in der Gruppe sind meist am schnellsten für ein Teil, das hinter einem Boss steckt.</p>

<h2>Herstellen</h2>
<p>Viele Sets werden hergestellt statt gedroppt. Das Rezept listet die Ressourcen und die nötige Berufsstufe; der Fashionista zeigt dir das Rezept direkt am Item. Herstellen ist oft günstiger als das fertige Item zu kaufen (du zahlst in Ressourcen und ein, zwei gemagten Exos statt dem vollen Marktpreis) aber es heißt, den richtigen Beruf zu leveln oder ein Gildenmitglied zu finden, das ihn hat.</p>

<h2>Einfach kaufen</h2>
<p>Manchmal ist deine Zeit mehr wert als die Kamas. Der Markt ist die Überholspur: Item suchen, Preise vergleichen, kaufen. Preise schwanken mit dem Angebot, also ist ein heute überteuertes Teil nächste Woche vielleicht billig. Wenn ein Build-Teil deinen Geldbeutel ausblutet, verbiete es im Tool und rechne neu: das nächstbeste Item kostet oft einen Bruchteil bei fast gleichem Ergebnis.</p>

<h2>Priorisiere, ruiniere dich nicht</h2>
<p>Du brauchst nicht das komplette Set am ersten Tag. Steck zuerst die günstigen Teile rein, sperr die, die du hast, und lass den Optimierer den Rest mit dem füllen, was du dir gerade leisten kannst. Rüste Teil für Teil auf, während deine Kamas wachsen. Ein "gut genug"-Set, das du wirklich trägst, schlägt ein perfektes, das du dir nicht leisten kannst.</p>

<p><em>Sieh dir Werte und Rezept eines Items an: <a href="/encyclopedia/">durchstöbere die Enzyklopädie.</a></em></p>
''',
            },
        },
    },

    # ------------------------------------------------------------------ #
    'comparing-builds': {
        'published': '2026-07-01',
        'i18n': {
            'en': {
                'title': "Comparing builds side by side: which set is better?",
                'desc': "You've got two sets and aren't sure which to wear. Throw them into the comparison and the Fashionista shows exactly what you gain and lose, stat by stat.",
                'lead': "You've got two sets and you're not sure which one to wear. Instead of squinting at two tabs, put them side by side and let the numbers decide.",
                'body': '''
<h2>Why compare at all</h2>
<p>Two builds can look similar and play completely differently. One has 200 more vitality; the other hits 8% harder. Eyeballing that across a dozen slots is hopeless. The comparison lines both sets up column by column so the trade-offs jump out: no spreadsheet, no guesswork.</p>

<h2>How to set it up</h2>
<p>On any solution page (yours or a shared build), hit <strong>Add to comparison</strong>. Do it on a second build (or a third, or a fourth) and open the <a href="/choose_compare_sets/">comparison</a>. You can also paste build share links straight in. Your cart sticks around as you browse, so you can collect candidates and compare them all at once.</p>

<h2>Reading the result</h2>
<p>Each build gets a column; with exactly two, you also get a <em>diff</em> column that spells out the gap on every stat. Items shared between sets line up, so you instantly see which pieces actually differ and which carry over. That's usually where the real decision lives, not in the totals, but in the two or three slots that aren't the same.</p>

<h2>What to compare</h2>
<p>The obvious use is "my current set vs. the optimizer's suggestion." But it's just as good for "PvM vs. PvP variant," "cheap vs. expensive version," or settling a guild argument by dropping two shared builds in together. Anytime you're torn between two directions, compare them instead of debating them.</p>

<p><em>Got two builds in mind? <a href="/choose_compare_sets/">Compare them now.</a></em></p>
''',
            },
            'fr': {
                'title': "Comparer deux builds côte à côte : lequel est meilleur ?",
                'desc': "T'as deux stuffs et tu sais pas lequel porter. Balance-les dans le comparateur : Dofus Fashionista te montre ce que tu gagnes et perds, stat par stat.",
                'lead': "T'as deux stuffs et tu sais pas lequel porter. Plutôt que de loucher sur deux onglets, mets-les côte à côte et laisse les chiffres trancher.",
                'body': '''
<h2>Pourquoi comparer</h2>
<p>Deux builds peuvent sembler proches et jouer complètement différemment. L'un a 200 vita de plus ; l'autre tape 8% plus fort. Juger ça à l'œil sur seize emplacements, c'est mission impossible. Le comparateur aligne les deux stuffs colonne par colonne pour que les compromis sautent aux yeux : pas de tableur, pas de devinette.</p>

<h2>Comment le lancer</h2>
<p>Sur n'importe quelle page de solution (la tienne ou un build partagé), clique sur <strong>Ajouter à la comparaison</strong>. Fais-le sur un deuxième build (ou un troisième, ou un quatrième) et ouvre le <a href="/choose_compare_sets/">comparateur</a>. Tu peux aussi coller directement des liens de partage. Ton panier reste en place pendant que tu navigues, donc tu collectes des candidats et tu compares tout d'un coup.</p>

<h2>Lire le résultat</h2>
<p>Chaque build a sa colonne ; avec exactement deux, t'as en plus une colonne <em>diff</em> qui détaille l'écart sur chaque stat. Les items communs aux deux stuffs s'alignent, donc tu vois direct quelles pièces diffèrent vraiment et lesquelles reviennent. C'est en général là que se joue la vraie décision, pas dans les totaux, mais dans les deux-trois emplacements qui ne sont pas les mêmes.</p>

<h2>Quoi comparer</h2>
<p>L'usage évident, c'est "mon stuff actuel vs la propo de l'optimiseur". Mais c'est aussi parfait pour "variante PvM vs PvP", "version cheap vs chère", ou clore un débat de guilde en mettant deux builds partagés ensemble. Dès que t'hésites entre deux directions, compare-les au lieu d'en débattre.</p>

<p><em>Deux builds en tête ? <a href="/choose_compare_sets/">Compare-les maintenant.</a></em></p>
''',
            },
            'es': {
                'title': "Comparar builds lado a lado: ¿cuál set es mejor?",
                'desc': "Tienes dos sets y no sabes cuál llevar. Mételos en el comparador y Dofus Fashionista te muestra qué ganas y qué pierdes en cada característica.",
                'lead': "Tienes dos sets y no sabes cuál llevar. En vez de bizquear entre dos pestañas, ponlos lado a lado y deja que los números decidan.",
                'body': '''
<h2>Por qué comparar</h2>
<p>Dos builds pueden parecer iguales y jugarse completamente distinto. Uno tiene 200 de vitalidad más; el otro pega un 8% más fuerte. Juzgar eso a ojo en una docena de ranuras es imposible. El comparador alinea los dos sets columna por columna para que los compromisos salten a la vista: sin hoja de cálculo, sin adivinar.</p>

<h2>Cómo montarlo</h2>
<p>En cualquier página de solución (la tuya o un build compartido), dale a <strong>Añadir a la comparación</strong>. Hazlo en un segundo build (o un tercero, o un cuarto) y abre el <a href="/choose_compare_sets/">comparador</a>. También puedes pegar enlaces de builds compartidos directamente. Tu carrito se queda mientras navegas, así que reúnes candidatos y los comparas todos de golpe.</p>

<h2>Leer el resultado</h2>
<p>Cada build tiene su columna; con exactamente dos, tienes además una columna <em>Dif.</em> que detalla la diferencia en cada característica. Los objetos compartidos entre sets se alinean, así que ves al instante qué piezas difieren de verdad y cuáles se repiten. Ahí suele estar la decisión real, no en los totales, sino en las dos o tres ranuras que no son iguales.</p>

<h2>Qué comparar</h2>
<p>El uso obvio es "mi set actual vs. la sugerencia del optimizador". Pero va igual de bien para "variante PvM vs. PvP", "versión barata vs. cara", o zanjar una discusión de gremio metiendo dos builds compartidos juntos. Cuando dudes entre dos direcciones, compáralas en vez de debatirlas.</p>

<p><em>¿Dos builds en mente? <a href="/choose_compare_sets/">Compáralos ahora.</a></em></p>
''',
            },
            'pt': {
                'title': "Comparar builds lado a lado: qual set é melhor?",
                'desc': "Você tem dois sets e não sabe qual usar. Jogue os dois no comparador e o Fashionista mostra exatamente o que você ganha e perde, atributo por atributo.",
                'lead': "Você tem dois sets e não sabe qual usar. Em vez de apertar os olhos entre duas abas, coloque-os lado a lado e deixe os números decidirem.",
                'body': '''
<h2>Por que comparar</h2>
<p>Dois builds podem parecer iguais e jogar de um jeito completamente diferente. Um tem 200 de vitalidade a mais; o outro bate 8% mais forte. Julgar isso no olho em uma dúzia de slots é impossível. O comparador alinha os dois sets coluna por coluna pra que os trade-offs saltem aos olhos: sem planilha, sem adivinhação.</p>

<h2>Como montar</h2>
<p>Em qualquer página de solução (a sua ou um build compartilhado), clique em <strong>Adicionar à comparação</strong>. Faça isso num segundo build (ou num terceiro, ou quarto) e abra o <a href="/choose_compare_sets/">comparador</a>. Você também pode colar links de builds compartilhados direto. Seu carrinho fica enquanto você navega, então você junta candidatos e compara todos de uma vez.</p>

<h2>Ler o resultado</h2>
<p>Cada build ganha uma coluna; com exatamente dois, você ainda ganha uma coluna <em>Dif.</em> que detalha a diferença em cada atributo. Os itens compartilhados entre os sets se alinham, então você vê na hora quais peças realmente diferem e quais se repetem. Geralmente é aí que mora a decisão de verdade, não nos totais, mas nos dois ou três slots que não são iguais.</p>

<h2>O que comparar</h2>
<p>O uso óbvio é "meu set atual vs. a sugestão do otimizador". Mas serve igual pra "variante PvM vs. PvP", "versão barata vs. cara", ou encerrar uma discussão de guilda colocando dois builds compartilhados juntos. Sempre que estiver dividido entre duas direções, compare em vez de debater.</p>

<p><em>Dois builds em mente? <a href="/choose_compare_sets/">Compare agora.</a></em></p>
''',
            },
            'de': {
                'title': "Builds nebeneinander vergleichen: welches Set ist besser?",
                'desc': "Du hast zwei Sets und weißt nicht, welches du trägst. Wirf sie in den Vergleich: der Fashionista zeigt genau, was du gewinnst und verlierst, Wert für Wert.",
                'lead': "Du hast zwei Sets und weißt nicht, welches du tragen sollst. Statt zwischen zwei Tabs zu schielen, stell sie nebeneinander und lass die Zahlen entscheiden.",
                'body': '''
<h2>Warum überhaupt vergleichen</h2>
<p>Zwei Builds können ähnlich aussehen und sich völlig anders spielen. Einer hat 200 Vitalität mehr; der andere haut 8% härter zu. Das über ein Dutzend Plätze nach Augenmaß zu beurteilen, ist aussichtslos. Der Vergleich stellt beide Sets Spalte für Spalte auf, sodass die Kompromisse ins Auge springen: keine Tabelle, kein Raten.</p>

<h2>So richtest du es ein</h2>
<p>Klick auf einer beliebigen Lösungsseite (deiner oder einem geteilten Build) auf <strong>Zum Vergleich hinzufügen</strong>. Mach das bei einem zweiten Build (oder einem dritten, oder vierten) und öffne den <a href="/choose_compare_sets/">Vergleich</a>. Du kannst auch Freigabelinks direkt einfügen. Dein Warenkorb bleibt beim Stöbern erhalten, du sammelst also Kandidaten und vergleichst sie alle auf einmal.</p>

<h2>Das Ergebnis lesen</h2>
<p>Jeder Build bekommt eine Spalte; bei genau zweien gibt es zusätzlich eine <em>Diff</em>-Spalte, die den Abstand bei jedem Wert aufschlüsselt. Items, die sich beide Sets teilen, stehen auf einer Linie, sodass du sofort siehst, welche Teile sich wirklich unterscheiden und welche gleich bleiben. Da liegt meist die echte Entscheidung, nicht in den Summen, sondern in den zwei, drei Plätzen, die nicht gleich sind.</p>

<h2>Was du vergleichen kannst</h2>
<p>Der naheliegende Einsatz ist "mein aktuelles Set vs. der Vorschlag des Optimierers". Aber es taugt genauso für "PvM- vs. PvP-Variante", "günstige vs. teure Version" oder um einen Gildenstreit zu klären, indem du zwei geteilte Builds zusammenwirfst. Immer wenn du zwischen zwei Richtungen schwankst, vergleich sie, statt zu diskutieren.</p>

<p><em>Zwei Builds im Kopf? <a href="/choose_compare_sets/">Vergleich sie jetzt.</a></em></p>
''',
            },
        },
    },

    'understanding-your-solution': {
        'published': '2026-07-01',
        'i18n': {
            'en': {
                'title': "Reading your solution page: what the result tells you",
                'desc': "The Fashionista handed you a full set. Now what? How to read the solution page: the items it picked, your final stats, and the warnings that actually matter.",
                'lead': "You hit generate and a full set appears. Before you copy it into the game, it pays to understand what the solution page is showing you, and what to do when something looks off.",
                'body': '''
<h2>The set it built</h2>
<p>Every slot shows the item the optimizer chose: weapon, hat, cloak, rings, the lot. Click any piece to see its stats or to <strong>switch it</strong> for another candidate; the totals update on the spot. The set isn't sacred: it's the best the solver found for the weights and limits you gave it, and it's yours to nudge.</p>

<h2>The stats you actually get</h2>
<p>The characteristics panel adds up every line across the whole set (power, damage, resistances, AP/MP, the works), including set bonuses. This is the number that matters, not what any single item shows. If a total looks low, that's usually the sign a weight needs bumping, not a broken build.</p>

<h2>When something's flagged</h2>
<p>Ask for a minimum the items can't reach (12 AP, a resistance floor, a set-bonus condition) and the page tells you instead of quietly ignoring it. A flagged line means "no legal set hits this here." Loosen the minimum, raise the level, or accept the trade-off; the warning is information, not a failure.</p>

<h2>Make it yours</h2>
<p>Switch any slot, lock the pieces you love so the solver keeps them, forbid the ones you'll never farm, and run it again. Happy with it? Share the build, or drop it into the <a href="/choose_compare_sets/">comparison</a> against your current gear to see exactly what you'd gain.</p>

<p><em>No solution yet? <a href="/setup/">Start a build.</a></em></p>
''',
            },
            'fr': {
                'title': "Lire ta page de solution : ce que le résultat te dit",
                'desc': "Dofus Fashionista t'a sorti un stuff complet. Et maintenant ? Lire la page de solution : les items choisis, tes stats finales, les avertissements importants.",
                'lead': "Tu cliques sur générer et un stuff complet apparaît. Avant de le recopier en jeu, ça vaut le coup de comprendre ce que la page de solution te montre, et quoi faire quand un truc cloche.",
                'body': '''
<h2>Le stuff que le site a construit</h2>
<p>Chaque emplacement affiche l'item que l'optimiseur a choisi : arme, chapeau, cape, anneaux, tout. Clique sur une pièce pour voir ses stats ou pour la <strong>remplacer</strong> par un autre candidat ; les totaux se mettent à jour direct. Le stuff n'est pas sacré : c'est le meilleur que le solveur a trouvé pour les poids et les limites que tu lui as donnés, et tu peux le retoucher.</p>

<h2>Les stats que t'obtiens vraiment</h2>
<p>Le panneau de caractéristiques additionne chaque ligne sur tout le stuff (puissance, dommages, résistances, PA/PM, tout), bonus de panoplie compris. C'est ce chiffre-là qui compte, pas ce qu'affiche un item isolé. Si un total te paraît faible, c'est en général le signe qu'un poids doit monter, pas que le build est cassé.</p>

<h2>Quand un truc est signalé</h2>
<p>Demande un minimum que les items ne peuvent pas atteindre (12 PA, un plancher de résistance, une condition de panoplie) et la page te le dit au lieu de l'ignorer en douce. Une ligne signalée veut dire "aucun stuff légal n'atteint ça ici". Assouplis le minimum, monte le niveau, ou accepte le compromis ; l'avertissement est une info, pas un échec.</p>

<h2>Fais-le tien</h2>
<p>Remplace n'importe quel emplacement, verrouille les pièces que t'adores pour que le solveur les garde, interdis celles que tu ne farmeras jamais, et relance. Satisfait ? Partage le build, ou balance-le dans le <a href="/choose_compare_sets/">comparateur</a> face à ton stuff actuel pour voir exactement ce que tu gagnerais.</p>

<p><em>Pas encore de solution ? <a href="/setup/">Lance un build.</a></em></p>
''',
            },
            'es': {
                'title': "Leer tu solución: lo que la página de resultado te dice",
                'desc': "Dofus Fashionista te sacó un set completo. ¿Y ahora? Lee la página de solución: los objetos elegidos, tus características finales y los avisos que importan.",
                'lead': "Le das a generar y aparece un set completo. Antes de copiarlo al juego, vale la pena entender qué te muestra la página de solución, y qué hacer cuando algo no cuadra.",
                'body': '''
<h2>El set que montó</h2>
<p>Cada ranura muestra el objeto que eligió el optimizador: arma, sombrero, capa, anillos, todo. Haz clic en cualquier pieza para ver sus características o para <strong>cambiarla</strong> por otro candidato; los totales se actualizan al momento. El set no es sagrado: es lo mejor que encontró el solver para los pesos y límites que le diste, y puedes ajustarlo.</p>

<h2>Las características que consigues de verdad</h2>
<p>El panel de características suma cada línea de todo el set (poder, daño, resistencias, PA/PM, todo), incluidos los bonus de set. Ese es el número que importa, no lo que muestra un objeto suelto. Si un total te parece bajo, suele ser la señal de que hay que subir un peso, no de que el build esté roto.</p>

<h2>Cuando algo sale marcado</h2>
<p>Pide un mínimo que los objetos no pueden alcanzar (12 PA, un suelo de resistencia, una condición de set) y la página te lo dice en vez de ignorarlo en silencio. Una línea marcada significa "ningún set legal llega a esto aquí". Relaja el mínimo, sube el nivel o acepta el compromiso; el aviso es información, no un fallo.</p>

<h2>Hazlo tuyo</h2>
<p>Cambia cualquier ranura, asegura las piezas que te encantan para que el solver las mantenga, prohíbe las que nunca vas a farmear y vuelve a lanzarlo. ¿Contento? Comparte el build, o mételo en el <a href="/choose_compare_sets/">comparador</a> frente a tu equipo actual para ver exactamente qué ganarías.</p>

<p><em>¿Aún sin solución? <a href="/setup/">Empieza un build.</a></em></p>
''',
            },
            'pt': {
                'title': "Ler sua solução: o que a página de resultado te diz",
                'desc': "O Fashionista te entregou um set completo. E agora? Como ler a página de solução: os itens escolhidos, seus atributos finais e os avisos que importam.",
                'lead': "Você clica em gerar e aparece um set completo. Antes de copiar pro jogo, vale entender o que a página de solução está mostrando, e o que fazer quando algo parece errado.",
                'body': '''
<h2>O set que ela montou</h2>
<p>Cada slot mostra o item que o otimizador escolheu: arma, chapéu, capa, anéis, tudo. Clique em qualquer peça pra ver os atributos ou pra <strong>trocá-la</strong> por outro candidato; os totais atualizam na hora. O set não é sagrado: é o melhor que o solver achou pros pesos e limites que você deu, e dá pra ajustar.</p>

<h2>Os atributos que você realmente ganha</h2>
<p>O painel de características soma cada linha do set inteiro (potência, dano, resistências, PA/PM, tudo), incluindo bônus de conjunto. É esse número que importa, não o que um item isolado mostra. Se um total parece baixo, geralmente é sinal de que um peso precisa subir, não de que o build está quebrado.</p>

<h2>Quando algo é sinalizado</h2>
<p>Peça um mínimo que os itens não conseguem atingir (12 PA, um piso de resistência, uma condição de conjunto) e a página te avisa em vez de ignorar em silêncio. Uma linha sinalizada quer dizer "nenhum set legal alcança isso aqui". Afrouxe o mínimo, suba o nível ou aceite o trade-off; o aviso é informação, não uma falha.</p>

<h2>Deixe do seu jeito</h2>
<p>Troque qualquer slot, trave as peças que você ama pra o solver mantê-las, proíba as que você nunca vai farmar e rode de novo. Curtiu? Compartilhe o build, ou jogue no <a href="/choose_compare_sets/">comparador</a> contra o seu equipamento atual pra ver exatamente o que você ganharia.</p>

<p><em>Ainda sem solução? <a href="/setup/">Comece um build.</a></em></p>
''',
            },
            'de': {
                'title': "Deine Lösung lesen: was die Ergebnisseite wirklich sagt",
                'desc': "Der Fashionista hat dir ein komplettes Set gebaut. Und jetzt? Wie du die Lösungsseite liest: die gewählten Items, deine Endwerte und die Warnungen, die zählen.",
                'lead': "Du klickst auf Generieren und ein komplettes Set erscheint. Bevor du es ins Spiel überträgst, lohnt es sich zu verstehen, was die Lösungsseite dir zeigt, und was zu tun ist, wenn etwas nicht passt.",
                'body': '''
<h2>Das Set, das er gebaut hat</h2>
<p>Jeder Platz zeigt das Item, das der Optimierer gewählt hat: Waffe, Hut, Umhang, Ringe, alles. Klick auf ein Teil, um seine Werte zu sehen oder es gegen einen anderen Kandidaten <strong>auszutauschen</strong>; die Summen aktualisieren sich sofort. Das Set ist nicht in Stein gemeißelt: es ist das Beste, was der Solver für die Gewichte und Grenzen gefunden hat, die du ihm gegeben hast, und du darfst nachjustieren.</p>

<h2>Die Werte, die du wirklich bekommst</h2>
<p>Das Eigenschaften-Feld summiert jede Zeile über das ganze Set (Schlagkraft, Schaden, Resistenzen, AP/BP, alles), Set-Boni inklusive. Diese Zahl zählt, nicht was ein einzelnes Item anzeigt. Wirkt eine Summe niedrig, ist das meist das Zeichen, dass ein Gewicht hoch muss, nicht dass der Build kaputt ist.</p>

<h2>Wenn etwas markiert ist</h2>
<p>Verlang ein Minimum, das die Items nicht erreichen können (12 AP, eine Resistenz-Untergrenze, eine Set-Bedingung) und die Seite sagt es dir, statt es stillschweigend zu ignorieren. Eine markierte Zeile heißt "kein zulässiges Set schafft das hier". Lockere das Minimum, erhöhe die Stufe oder akzeptiere den Kompromiss; die Warnung ist eine Info, kein Fehler.</p>

<h2>Mach es zu deinem</h2>
<p>Tausch jeden Platz, sperr die Teile, die du liebst, damit der Solver sie behält, verbiete die, die du nie farmst, und lass es neu laufen. Zufrieden? Teil den Build oder wirf es in den <a href="/choose_compare_sets/">Vergleich</a> gegen deine aktuelle Ausrüstung, um genau zu sehen, was du gewinnen würdest.</p>

<p><em>Noch keine Lösung? <a href="/setup/">Starte einen Build.</a></em></p>
''',
            },
        },
    },

    'tuning-your-weights': {
        'published': '2026-07-02',
        'i18n': {
            'en': {
                'title': "Tuning your weights: tell the optimizer what matters",
                'desc': "The weights page is where a generic set becomes your set. What the numbers mean, presets vs custom weights, and the mistakes that quietly ruin a solution.",
                'lead': "The optimizer doesn't guess what you want: it maximizes exactly what you tell it to. The weights page is where you tell it. Five minutes here beats an hour of switching items by hand.",
                'body': '''
<h2>What a weight actually is</h2>
<p>Every characteristic gets a number: how many points of value one unit of that stat is worth to you. The solver adds it all up across every candidate set and returns the highest total. A weight of 0 means "I don't care at all": the stat can end up at anything. A big weight means the solver will sacrifice other things to get it. There is no magic scale; only the ratios between your weights matter.</p>

<h2>Presets first, custom second</h2>
<p>The wizard's questions (element, playstyle, level) generate a sensible starting profile, and the <a href="/smartbuild/">smart build</a> does the same from a text description. Start there. Then open the weights page and nudge: hunting resistances for a tanky feel, raising crit for a crit build, zeroing prospecting if you never farm. Small edits to a good preset beat writing twenty numbers from scratch.</p>

<h2>Weights are wishes; minimums are rules</h2>
<p>If something is non-negotiable (12 AP, 6 MP, a vitality floor), don't inflate its weight: set a <strong>minimum</strong> instead. A minimum is a hard constraint the solver must satisfy; a weight is a preference it trades against everything else. Overweighting AP "to be safe" is the classic mistake: the solver chases AP the set already has and neglects the stats you actually wanted.</p>

<h2>When the result looks off</h2>
<p>A weird solution is almost always the weights talking. Too much vitality and no damage? Your vitality weight dominates. An empty slot? No item there scores positive value under your weights. Iterate: change one number, re-run, compare. The <a href="/choose_compare_sets/">comparison</a> shows exactly what your edit bought you.</p>

<p><em>Ready to fine-tune? <a href="/setup/">Open a build</a> and head to the weights page.</em></p>
''',
            },
            'fr': {
                'title': "Bien régler tes poids : dire à l'optimiseur ce qui compte",
                'desc': "La page des poids, c'est là qu'un stuff générique devient ton stuff. Ce que veulent dire les chiffres, presets ou poids perso, et les erreurs qui ruinent tout.",
                'lead': "L'optimiseur ne devine pas ce que tu veux : il maximise exactement ce que tu lui dis. La page des poids, c'est là que tu lui dis. Cinq minutes ici valent mieux qu'une heure à changer les items à la main.",
                'body': '''
<h2>C'est quoi, un poids</h2>
<p>Chaque caractéristique reçoit un nombre : combien de points de valeur vaut une unité de cette stat pour toi. Le solveur additionne tout sur chaque stuff candidat et renvoie le meilleur total. Un poids de 0 veut dire «&nbsp;je m'en fiche complètement&nbsp;» : la stat peut finir n'importe où. Un gros poids, et le solveur sacrifiera le reste pour l'obtenir. Il n'y a pas d'échelle magique ; seuls les rapports entre tes poids comptent.</p>

<h2>Preset d'abord, personnalisation ensuite</h2>
<p>Les questions de l'assistant (élément, style de jeu, niveau) génèrent un profil de départ raisonnable, et le <a href="/smartbuild/">build intelligent</a> fait pareil depuis une description texte. Pars de là. Puis ouvre la page des poids et ajuste : monte les résistances pour un feeling tanky, monte le critique pour un build crit, mets la prospection à zéro si tu ne farmes jamais. Retoucher un bon preset bat l'écriture de vingt chiffres à partir de rien.</p>

<h2>Les poids sont des souhaits ; les minimums sont des règles</h2>
<p>Si quelque chose est non négociable (12 PA, 6 PM, un plancher de vitalité), ne gonfle pas son poids : mets un <strong>minimum</strong> à la place. Un minimum est une contrainte dure que le solveur doit satisfaire ; un poids est une préférence qu'il arbitre contre tout le reste. Surpondérer les PA «&nbsp;par sécurité&nbsp;» est l'erreur classique : le solveur court après des PA que le stuff a déjà et néglige les stats que tu voulais vraiment.</p>

<h2>Quand le résultat semble bizarre</h2>
<p>Une solution étrange, c'est presque toujours les poids qui parlent. Trop de vitalité et pas de dégâts ? Ton poids vitalité domine. Un emplacement vide ? Aucun item n'y apporte de valeur positive avec tes poids. Itère : change un chiffre, relance, compare. Le <a href="/choose_compare_sets/">comparateur</a> montre exactement ce que ta retouche t'a acheté.</p>

<p><em>Prêt à affiner ? <a href="/setup/">Ouvre un build</a> et va sur la page des poids.</em></p>
''',
            },
            'es': {
                'title': "Ajustar tus pesos: dile al optimizador lo que importa",
                'desc': "La página de pesos es donde un set genérico se vuelve tuyo. Qué significan los números, presets o pesos personalizados, y los errores que arruinan todo.",
                'lead': "El optimizador no adivina lo que quieres: maximiza exactamente lo que le dices. La página de pesos es donde se lo dices. Cinco minutos aquí valen más que una hora cambiando objetos a mano.",
                'body': '''
<h2>Qué es un peso</h2>
<p>Cada característica recibe un número: cuántos puntos de valor vale para ti una unidad de esa característica. El solver lo suma todo en cada set candidato y devuelve el mejor total. Un peso de 0 significa "no me importa nada": la característica puede acabar en cualquier valor. Un peso grande, y el solver sacrificará el resto para conseguirla. No hay escala mágica; solo importan las proporciones entre tus pesos.</p>

<h2>Primero el preset, después lo personalizado</h2>
<p>Las preguntas del asistente (elemento, estilo de juego, nivel) generan un perfil de partida razonable, y el <a href="/smartbuild/">build inteligente</a> hace lo mismo desde una descripción de texto. Empieza ahí. Luego abre la página de pesos y ajusta: sube las resistencias para un toque tanque, sube el crítico para un build de críticos, pon la prospección a cero si nunca farmeas. Retocar un buen preset gana a escribir veinte números desde cero.</p>

<h2>Los pesos son deseos; los mínimos son reglas</h2>
<p>Si algo no es negociable (12 PA, 6 PM, un suelo de vitalidad), no infles su peso: pon un <strong>mínimo</strong>. Un mínimo es una restricción dura que el solver debe cumplir; un peso es una preferencia que negocia contra todo lo demás. Sobreponderar los PA "por seguridad" es el error clásico: el solver persigue PA que el set ya tiene y descuida las características que de verdad querías.</p>

<h2>Cuando el resultado se ve raro</h2>
<p>Una solución extraña casi siempre son los pesos hablando. ¿Mucha vitalidad y nada de daño? Tu peso de vitalidad domina. ¿Una ranura vacía? Ningún objeto aporta ahí valor positivo con tus pesos. Itera: cambia un número, relanza, compara. El <a href="/choose_compare_sets/">comparador</a> muestra exactamente qué te compró tu ajuste.</p>

<p><em>¿Listo para afinar? <a href="/setup/">Abre un build</a> y ve a la página de pesos.</em></p>
''',
            },
            'pt': {
                'title': "Ajustar seus pesos: diga ao otimizador o que importa",
                'desc': "A página de pesos é onde um set genérico vira o seu. O que os números significam, presets ou pesos personalizados, e os erros que arruínam tudo.",
                'lead': "O otimizador não adivinha o que você quer: ele maximiza exatamente o que você diz. A página de pesos é onde você diz. Cinco minutos aqui valem mais que uma hora trocando itens na mão.",
                'body': '''
<h2>O que é um peso</h2>
<p>Cada característica recebe um número: quantos pontos de valor uma unidade daquele atributo vale para você. O solver soma tudo em cada set candidato e devolve o melhor total. Peso 0 significa "não me importo nada": o atributo pode terminar em qualquer valor. Um peso grande, e o solver sacrifica o resto para consegui-lo. Não existe escala mágica; só as proporções entre os seus pesos importam.</p>

<h2>Preset primeiro, personalização depois</h2>
<p>As perguntas do assistente (elemento, estilo de jogo, nível) geram um perfil inicial razoável, e o <a href="/smartbuild/">build inteligente</a> faz o mesmo a partir de uma descrição em texto. Comece por aí. Depois abra a página de pesos e ajuste: suba as resistências para um jeito tanque, suba o crítico para um build de crítico, zere a prospecção se você nunca farma. Retocar um bom preset ganha de escrever vinte números do zero.</p>

<h2>Pesos são desejos; mínimos são regras</h2>
<p>Se algo é inegociável (12 PA, 6 PM, um piso de vitalidade), não infle o peso: defina um <strong>mínimo</strong>. Um mínimo é uma restrição dura que o solver precisa cumprir; um peso é uma preferência que ele negocia contra todo o resto. Superponderar PA "por garantia" é o erro clássico: o solver corre atrás de PA que o set já tem e negligencia os atributos que você queria de verdade.</p>

<h2>Quando o resultado parece estranho</h2>
<p>Uma solução esquisita é quase sempre culpa dos pesos. Muita vitalidade e nada de dano? Seu peso de vitalidade domina. Um slot vazio? Nenhum item ali soma valor positivo com os seus pesos. Itere: mude um número, rode de novo, compare. O <a href="/choose_compare_sets/">comparador</a> mostra exatamente o que o seu ajuste comprou.</p>

<p><em>Pronto para afinar? <a href="/setup/">Abra um build</a> e vá à página de pesos.</em></p>
''',
            },
            'de': {
                'title': "Gewichte einstellen: dem Optimierer sagen, was zählt",
                'desc': "Auf der Gewichte-Seite wird aus einem generischen Set dein Set. Was die Zahlen bedeuten, Presets oder eigene Gewichte, und welche Fehler alles ruinieren.",
                'lead': "Der Optimierer rät nicht, was du willst: er maximiert genau das, was du ihm sagst. Auf der Gewichte-Seite sagst du es ihm. Fünf Minuten hier schlagen eine Stunde Items-Tauschen von Hand.",
                'body': '''
<h2>Was ein Gewicht eigentlich ist</h2>
<p>Jede Eigenschaft bekommt eine Zahl: wie viele Wertpunkte dir eine Einheit dieses Werts bedeutet. Der Solver summiert alles über jedes Kandidaten-Set und liefert die höchste Gesamtsumme. Ein Gewicht von 0 heißt "völlig egal": der Wert kann irgendwo landen. Ein großes Gewicht, und der Solver opfert anderes dafür. Es gibt keine magische Skala; nur die Verhältnisse zwischen deinen Gewichten zählen.</p>

<h2>Erst Preset, dann Feintuning</h2>
<p>Die Fragen des Assistenten (Element, Spielstil, Stufe) erzeugen ein vernünftiges Startprofil, und das <a href="/smartbuild/">Smart Build</a> macht dasselbe aus einer Textbeschreibung. Fang dort an. Dann öffne die Gewichte-Seite und justiere nach: Resistenzen hoch für ein zäheres Set, Krit hoch für einen Krit-Build, Prospektion auf null, wenn du nie farmst. Ein gutes Preset nachzuschärfen schlägt zwanzig Zahlen aus dem Nichts.</p>

<h2>Gewichte sind Wünsche; Minima sind Regeln</h2>
<p>Wenn etwas nicht verhandelbar ist (12 AP, 6 BP, eine Vitalitäts-Untergrenze), bläh nicht das Gewicht auf: setz stattdessen ein <strong>Minimum</strong>. Ein Minimum ist eine harte Bedingung, die der Solver erfüllen muss; ein Gewicht ist eine Vorliebe, die er gegen alles andere abwägt. AP "zur Sicherheit" zu übergewichten ist der Klassiker: der Solver jagt AP hinterher, die das Set längst hat, und vernachlässigt die Werte, die du eigentlich wolltest.</p>

<h2>Wenn das Ergebnis komisch aussieht</h2>
<p>Eine seltsame Lösung sind fast immer die Gewichte. Viel Vitalität, kein Schaden? Dein Vitalitätsgewicht dominiert. Ein leerer Platz? Kein Item bringt dort mit deinen Gewichten positiven Wert. Iteriere: eine Zahl ändern, neu laufen lassen, vergleichen. Der <a href="/choose_compare_sets/">Vergleich</a> zeigt genau, was dir die Änderung gebracht hat.</p>

<p><em>Bereit zum Feintuning? <a href="/setup/">Öffne einen Build</a> und geh zur Gewichte-Seite.</em></p>
''',
            },
        },
    },

    'forgemagie-planning': {
        'published': '2026-07-02',
        'i18n': {
            'en': {
                'title': "Planning a maging run: simulate before you burn kamas",
                'desc': "Smithmagic is a money pit when you improvise. How the simulator works (sink, over/exo weight, the 101 cap) and how to plan a run before you buy runes.",
                'lead': "Every mager has a story about the item they destroyed at 3 a.m. The simulator exists so that story isn't yours: plan the runs, see what can pass, then spend.",
                'body': '''
<h2>What the simulator does</h2>
<p>Open the <a href="/forgemagie/">smithmagic simulator</a>, pick an item, and set the stats you want on it. The tool knows every stat's rune weight and the item's sink, and tells you whether your plan is even possible, before you buy anything.</p>

<h2>Sink, in one paragraph</h2>
<p>Every stat you push above the item's natural roll costs weight, and the item only has so much room. The simulator tracks that budget for you: a plan that fits reads as safe, a tight one reads as risky, and an impossible one is called out in red. No more discovering the hard way that your dream line never fit.</p>

<h2>The two rules that kill plans</h2>
<p>First, a stat’s final weight is capped at <strong>101</strong>. If its natural maximum weighs more, that maximum is the limit. Second, a line that ends up <strong>30 weight or more past the item's own roll</strong> only lands on a critical success, commonly estimated around 1% per rune: AP, MP, range, a summon, and % spell damage from its second point. In Dofus Retro the critical hit rune weighs 30 instead of 10, so a crit pushed past the item's roll is a 1% line there as well. The tool marks those lines so you budget them as a long grind, not a quick job.</p>

<h2>Small runes first</h2>
<p>Every rune that lands makes the item heavier, and a heavier item makes the next throw harder. So approach the line you want with the small runes and finish it with the big one: the same two runes are worth more in that order. The simulator suggests them that way, and the rune list reads in throw order.</p>

<h2>What a failure costs</h2>
<p>The sink pays first, and only what it cannot cover comes off your stats. The rune then eats lines it can reach, so a small rune never threatens a heavy line like AP, and it stops at the item's craft minimum while any other line can still pay. The line you were raising resists but is not immune. The simulator drops the same way, so a session tells you what a bad run really looks like before you pay for one.</p>

<h2>A sane workflow</h2>
<p>Generate your target build first, so you know which stats the set actually needs. Then simulate the maging on each candidate item and compare: sometimes hunting a different item beats overmaging the one you own. When the plan reads safe, buy the runes, and not before.</p>

<p><em>Got an item in mind? <a href="/forgemagie/">Open the simulator</a> and test your plan.</em></p>
''',
            },
            'fr': {
                'title': "Planifier ta forgemagie : simule avant de brûler tes kamas",
                'desc': "La forgemagie est un gouffre à kamas quand on improvise. Comprends le simulateur (puits, poids over/exo, plafond 101) et planifie avant d'acheter des runes.",
                'lead': "Chaque forgemage a une histoire d'objet détruit à 3 h du matin. Le simulateur existe pour que cette histoire ne soit pas la tienne : planifie, vois ce qui peut passer, puis dépense.",
                'body': '''
<h2>Ce que fait le simulateur</h2>
<p>Ouvre le <a href="/forgemagie/">simulateur de forgemagie</a>, choisis un objet, et pose les stats que tu veux dessus. L'outil connaît le poids de rune de chaque stat et le puits de l'objet, et te dit si ton plan est seulement possible, avant d'acheter quoi que ce soit.</p>

<h2>Le puits, en un paragraphe</h2>
<p>Chaque stat que tu montes au-dessus du jet naturel de l'objet coûte du poids, et l'objet n'a qu'une marge limitée. Le simulateur suit ce budget pour toi : un plan qui rentre s'affiche comme sûr, un plan serré comme risqué, et un plan impossible est signalé en rouge. Fini de découvrir à tes dépens que ta ligne de rêve ne rentrait pas.</p>

<h2>Les deux règles qui tuent les plans</h2>
<p>D'abord, le poids final d’une stat est limité à <strong>101</strong>. Si son jet naturel maximal pèse plus, ce jet est la limite. Ensuite, une ligne qui finit <strong>à 30 de poids ou plus au-delà du roll de l'objet</strong> ne passe que sur un succès critique, estimé autour de 1% par rune : PA, PM, PO, une invocation, et les % dommages aux sorts à partir du deuxième point. En Dofus Retro la rune Cri pèse 30 au lieu de 10, donc un coup critique poussé au-delà du roll de l'objet y est aussi une ligne à 1%. L'outil marque ces lignes pour que tu les budgètes comme un long grind, pas comme une affaire vite pliée.</p>

<h2>Les petites runes d'abord</h2>
<p>Chaque rune qui passe alourdit l'objet, et un objet plus lourd rend le jet suivant plus dur. Approche donc la ligne visée avec les petites runes et termine avec la grosse : les deux mêmes runes valent plus dans cet ordre. Le simulateur les conseille ainsi, et la liste des runes se lit dans l'ordre des jets.</p>

<h2>Ce que coûte un échec</h2>
<p>Le puits paie en premier, et seul ce qu'il ne couvre pas part de tes stats. La rune mange ensuite les lignes qu'elle peut atteindre, donc une petite rune ne menace jamais une ligne lourde comme le PA, et elle s'arrête au jet minimum de l'objet tant qu'une autre ligne peut payer. La ligne que tu montais résiste, sans être à l'abri. Le simulateur perd de la même manière, donc une session te montre à quoi ressemble vraiment une mauvaise série avant que tu la paies.</p>

<h2>Un déroulé sain</h2>
<p>Génère d'abord ton build cible, pour savoir quelles stats le stuff attend vraiment. Puis simule la forgemagie sur chaque objet candidat et compare : parfois, chasser un autre objet vaut mieux qu'overmager celui que tu possèdes. Quand le plan s'affiche sûr, achète les runes, et pas avant.</p>

<p><em>Un objet en tête ? <a href="/forgemagie/">Ouvre le simulateur</a> et teste ton plan.</em></p>
''',
            },
            'es': {
                'title': "Planificar tu forjamagia: simula antes de quemar kamas",
                'desc': "La forjamagia es un pozo de kamas cuando improvisas. Cómo funciona el simulador (pozo, peso over/exo, límite de 101) y cómo planificar antes de comprar runas.",
                'lead': "Todo forjamago tiene una historia de un objeto destruido a las 3 de la mañana. El simulador existe para que esa historia no sea la tuya: planifica, mira qué puede pasar, y luego gasta.",
                'body': '''
<h2>Qué hace el simulador</h2>
<p>Abre el <a href="/forgemagie/">simulador de forjamagia</a>, elige un objeto y pon las características que quieres en él. La herramienta conoce el peso de runa de cada característica y el pozo del objeto, y te dice si tu plan es siquiera posible, antes de comprar nada.</p>

<h2>El pozo, en un párrafo</h2>
<p>Cada característica que subes por encima de la tirada natural del objeto cuesta peso, y el objeto solo tiene un margen limitado. El simulador lleva ese presupuesto por ti: un plan que cabe se muestra seguro, uno justo se muestra arriesgado, y uno imposible se marca en rojo. Se acabó descubrir por las malas que tu línea soñada nunca cabía.</p>

<h2>Las dos reglas que matan planes</h2>
<p>Primero, el peso final de una característica se limita a <strong>101</strong>. Si su tirada máxima natural pesa más, esa tirada es el límite. Segundo, una línea que acaba <strong>30 de peso o más por encima de la tirada del objeto</strong> solo pasa con un éxito crítico, estimado en torno al 1% por runa: PA, PM, alcance, una invocación y los % daños de hechizos a partir del segundo punto. En Dofus Retro la runa de golpe crítico pesa 30 en vez de 10, así que un crítico empujado por encima de la tirada del objeto también es una línea del 1% allí. La herramienta señala esas líneas para que las presupuestes como un grind largo, no como algo rápido.</p>

<h2>Primero las runas pequeñas</h2>
<p>Cada runa que pasa hace el objeto más pesado, y un objeto más pesado vuelve más difícil el siguiente lanzamiento. Acerca la línea que quieres con las runas pequeñas y termínala con la grande: las mismas dos runas valen más en ese orden. El simulador las aconseja así, y la lista de runas se lee en orden de lanzamiento.</p>

<h2>Lo que cuesta un fallo</h2>
<p>El pozo paga primero, y solo lo que no cubre sale de tus características. La runa se come luego las líneas que alcanza, así que una runa pequeña nunca amenaza una línea pesada como los PA, y se detiene en la tirada mínima del objeto mientras otra línea pueda pagar. La línea que subías resiste, pero no es intocable. El simulador pierde igual, así que una sesión te enseña cómo es de verdad una mala racha antes de pagarla.</p>

<h2>Un flujo sensato</h2>
<p>Genera primero tu build objetivo, para saber qué características necesita de verdad el set. Luego simula la forja en cada objeto candidato y compara: a veces cazar otro objeto gana a overmagear el que ya tienes. Cuando el plan se muestre seguro, compra las runas, y no antes.</p>

<p><em>¿Un objeto en mente? <a href="/forgemagie/">Abre el simulador</a> y prueba tu plan.</em></p>
''',
            },
            'pt': {
                'title': "Planejar sua forjamagia: simule antes de queimar kamas",
                'desc': "Forjamagia é um poço de kamas quando você improvisa. Como funciona o simulador (poço, peso over/exo, teto de 101) e como planejar antes de comprar runas.",
                'lead': "Todo forjamago tem uma história de item destruído às 3 da manhã. O simulador existe para que essa história não seja a sua: planeje, veja o que pode passar, depois gaste.",
                'body': '''
<h2>O que o simulador faz</h2>
<p>Abra o <a href="/forgemagie/">simulador de forjamagia</a>, escolha um item e defina os atributos que você quer nele. A ferramenta conhece o peso de runa de cada atributo e o poço do item, e diz se o seu plano é sequer possível, antes de comprar qualquer coisa.</p>

<h2>O poço, em um parágrafo</h2>
<p>Cada atributo que você sobe acima do jet natural do item custa peso, e o item só tem uma margem limitada. O simulador acompanha esse orçamento por você: um plano que cabe aparece como seguro, um apertado como arriscado, e um impossível é marcado em vermelho. Chega de descobrir do jeito difícil que a sua linha dos sonhos nunca coube.</p>

<h2>As duas regras que matam planos</h2>
<p>Primeiro, o peso final de um atributo é limitado a <strong>101</strong>. Se a rolagem natural máxima pesar mais, ela é o limite. Segundo, uma linha que termina <strong>30 de peso ou mais acima da rolagem do item</strong> só passa com um sucesso crítico, estimado em torno de 1% por runa: PA, PM, alcance, uma invocação e os % de danos de feitiços a partir do segundo ponto. No Dofus Retro a runa de golpe crítico pesa 30 em vez de 10, então um crítico empurrado acima da rolagem do item também é uma linha de 1% lá. A ferramenta marca essas linhas para você orçá-las como um grind longo, não como serviço rápido.</p>

<h2>Primeiro as runas pequenas</h2>
<p>Cada runa que passa deixa o item mais pesado, e um item mais pesado torna o lançamento seguinte mais difícil. Aproxime a linha que você quer com as runas pequenas e termine com a grande: as mesmas duas runas valem mais nessa ordem. O simulador as sugere assim, e a lista de runas se lê na ordem dos lançamentos.</p>

<h2>O que custa uma falha</h2>
<p>O poço paga primeiro, e só o que ele não cobre sai dos seus atributos. A runa come então as linhas que alcança, então uma runa pequena nunca ameaça uma linha pesada como os PA, e ela para na rolagem mínima do item enquanto outra linha puder pagar. A linha que você subia resiste, mas não fica imune. O simulador perde do mesmo jeito, então uma sessão mostra como é de verdade uma má sequência antes de você pagar por uma.</p>

<h2>Um fluxo saudável</h2>
<p>Gere primeiro o seu build alvo, para saber quais atributos o set realmente precisa. Depois simule a forja em cada item candidato e compare: às vezes caçar outro item ganha de overmagear o que você já tem. Quando o plano aparecer seguro, compre as runas, e não antes.</p>

<p><em>Um item em mente? <a href="/forgemagie/">Abra o simulador</a> e teste seu plano.</em></p>
''',
            },
            'de': {
                'title': "Schmiedmagie planen: erst der Simulator, dann die Kamas",
                'desc': "Schmiedmagie ist ein Kama-Grab, wenn man improvisiert. Wie der Simulator funktioniert (Senke, Over/Exo-Gewicht, 101-Grenze) und wie du vorher planst.",
                'lead': "Jeder Schmiedmagier hat eine Geschichte über das Item, das er um 3 Uhr nachts zerstört hat. Den Simulator gibt es, damit diese Geschichte nicht deine wird: planen, sehen was durchgehen kann, dann ausgeben.",
                'body': '''
<h2>Was der Simulator macht</h2>
<p>Öffne den <a href="/forgemagie/">Schmiedmagie-Simulator</a>, wähl ein Item und setz die Werte, die du darauf willst. Das Tool kennt das Runengewicht jedes Werts und die Senke des Items, und sagt dir, ob dein Plan überhaupt möglich ist, bevor du irgendetwas kaufst.</p>

<h2>Die Senke, in einem Absatz</h2>
<p>Jeder Wert, den du über den natürlichen Wurf des Items hinaus treibst, kostet Gewicht, und das Item hat nur begrenzten Spielraum. Der Simulator führt dieses Budget für dich: ein Plan, der passt, gilt als sicher, ein knapper als riskant, und ein unmöglicher wird rot markiert. Nie wieder auf die harte Tour lernen, dass die Traumzeile nie gepasst hätte.</p>

<h2>Die zwei Regeln, die Pläne killen</h2>
<p>Erstens darf das Gesamtgewicht eines Werts höchstens <strong>101</strong> betragen. Wiegt sein natürlicher Höchstwert mehr, gilt dieser als Grenze. Zweitens gelingt eine Zeile, die am Ende <strong>30 Gewicht oder mehr über dem eigenen Wurf des Gegenstands</strong> liegt, nur bei einem kritischen Erfolg, üblicherweise um 1% pro Rune geschätzt: AP, BP, Reichweite, eine Beschwörung und % Zauberschaden ab dem zweiten Punkt. In Dofus Retro wiegt die Kritisch-Rune 30 statt 10, also ist ein über den Wurf des Gegenstands gedrückter Kritischer dort ebenfalls eine 1%-Zeile. Das Tool kennzeichnet diese Zeilen, damit du sie als langen Grind einplanst, nicht als schnelle Nummer.</p>

<h2>Kleine Runen zuerst</h2>
<p>Jede Rune, die gelingt, macht den Gegenstand schwerer, und ein schwererer Gegenstand macht den nächsten Wurf härter. Nähere dich der gewünschten Zeile also mit den kleinen Runen und beende sie mit der großen: dieselben zwei Runen sind in dieser Reihenfolge mehr wert. Der Simulator schlägt sie so vor, und die Runenliste steht in Wurfreihenfolge.</p>

<h2>Was ein Fehlschlag kostet</h2>
<p>Die Senke zahlt zuerst, und nur was sie nicht deckt geht von deinen Werten ab. Die Rune frisst dann Zeilen, die sie erreicht, eine kleine Rune bedroht also nie eine schwere Zeile wie AP, und sie stoppt am Mindestwurf des Gegenstands, solange eine andere Zeile zahlen kann. Die Zeile, die du hochgezogen hast, wehrt sich, ist aber nicht sicher. Der Simulator verliert genauso, eine Sitzung zeigt dir also, wie eine schlechte Serie wirklich aussieht, bevor du eine bezahlst.</p>

<h2>Ein vernünftiger Ablauf</h2>
<p>Erzeuge zuerst deinen Ziel-Build, damit du weißt, welche Werte das Set wirklich braucht. Dann simuliere die Schmiedmagie auf jedem Kandidaten-Item und vergleiche: manchmal schlägt die Jagd nach einem anderen Item das Overmagen des eigenen. Erst wenn der Plan sicher aussieht, kauf die Runen, und nicht vorher.</p>

<p><em>Ein Item im Kopf? <a href="/forgemagie/">Öffne den Simulator</a> und teste deinen Plan.</em></p>
''',
            },
        },
    },
    'crafting-and-professions': {
        'published': '2026-07-10',
        'i18n': {
            'en': {
                'title': 'Crafting and professions in Dofus, version by version',
                'desc': "Where a recipe comes from, which profession crafts it and where the ingredients drop: how to plan a craft with the encyclopedia, in every Dofus version.",
                'lead': "Crafting looks simple until you need one missing ingredient at the worst moment. Here is how to plan a craft from the item page down to the monsters you will actually hunt.",
                'body': '''
<h2>Start from the item, not from the recipe</h2>
<p>Open any craftable item in the <a href="/encyclopedia/">encyclopedia</a> and the recipe sits right on its page, with the profession that crafts it and, where the game defines one, the level it asks for. Special workbench recipes that no player profession can learn simply show no profession line: that is the game's own data, not a gap.</p>

<h2>Every ingredient is one click away</h2>
<p>Each ingredient in a recipe links to its own resource page: what else it is used to craft, and which monsters drop it with their rates. That last part turns a shopping list into a hunting plan: if the resource drops from a monster you can farm, you can decide whether to buy or to hunt with actual numbers instead of guesses.</p>

<h2>Professions differ by version</h2>
<p>The profession behind a recipe is not the same story in every version. Modern Dofus merged the old crafting professions, so a sword recipe belongs to the unified Smith. Dofus Retro (1.29) still lives before that merge: the encyclopedia shows the era-accurate professions like Sword Smith or Hammer Smith, and recipes there carry no level requirement because the 1.29 data defines none. Dofus Touch sits in between with its own set of professions. The tool reads each version's own game files, so what you see matches what your version actually plays like.</p>

<h2>Resources are searchable too</h2>
<p>The encyclopedia search does not stop at equipment: type a resource name and you will land on its page directly, in any of the five supported languages, accents optional. From there, the "used to craft" list answers the reverse question: is this thing in my bank worth keeping?</p>

<h2>Planning a craft for a build</h2>
<p>The practical loop: generate your build, open the items the optimizer picked, and check their recipes. If a piece is craftable, its ingredients and their drop sources tell you whether crafting beats buying on your server. Keep the resource pages open while you farm; the drop rates are per monster, so you can pick the target that actually pays.</p>

<p><em>Missing one ingredient right now? <a href="/encyclopedia/">Search it in the encyclopedia</a> and see who drops it.</em></p>
''',
            },
            'fr': {
                'title': 'Craft et métiers sur Dofus, version par version',
                'desc': "D'où vient une recette, quel métier la fabrique et où droppent les ingrédients : comment planifier un craft avec l'encyclopédie, dans chaque version de Dofus.",
                'lead': "Le craft a l'air simple jusqu'au moment où il manque un ingrédient au pire moment. Voici comment planifier un craft depuis la page de l'objet jusqu'aux monstres que tu vas vraiment chasser.",
                'body': '''
<h2>Pars de l'objet, pas de la recette</h2>
<p>Ouvre n'importe quel objet fabricable dans l'<a href="/encyclopedia/">encyclopédie</a> : la recette est sur sa page, avec le métier qui la fabrique et, quand le jeu en définit un, le niveau demandé. Les recettes d'établis spéciaux qu'aucun métier de joueur ne peut apprendre n'affichent simplement pas de ligne de métier : c'est la donnée du jeu, pas un oubli.</p>

<h2>Chaque ingrédient est à un clic</h2>
<p>Chaque ingrédient d'une recette mène à sa propre page de ressource : ce qu'il sert à fabriquer d'autre, et quels monstres le droppent avec leurs taux. C'est ce qui transforme une liste de courses en plan de chasse : si la ressource tombe sur un monstre farmable, tu décides d'acheter ou de chasser avec de vrais chiffres plutôt qu'au doigt mouillé.</p>

<h2>Les métiers changent selon la version</h2>
<p>Le métier derrière une recette ne raconte pas la même histoire partout. Le Dofus moderne a fusionné les anciens métiers de forge, donc une recette d'épée appartient au Forgeron unifié. Dofus Retro (1.29) vit encore avant cette fusion : l'encyclopédie y montre les métiers d'époque comme Forgeur d'Épées ou Forgeur de Marteaux, et les recettes n'y portent pas de niveau requis parce que les données 1.29 n'en définissent pas. Dofus Touch a son propre jeu de métiers, entre les deux. L'outil lit les fichiers de jeu de chaque version : ce que tu vois correspond à ce que ta version joue vraiment.</p>

<h2>Les ressources aussi se cherchent</h2>
<p>La recherche de l'encyclopédie ne s'arrête pas aux équipements : tape un nom de ressource et tu arrives directement sur sa page, dans n'importe laquelle des cinq langues du site, accents facultatifs. De là, la liste «&nbsp;Sert à fabriquer&nbsp;» répond à la question inverse : ce truc dans ma banque vaut-il la peine d'être gardé ?</p>

<h2>Planifier un craft pour un build</h2>
<p>La boucle pratique : génère ton build, ouvre les objets choisis par l'optimiseur et regarde leurs recettes. Si une pièce est fabricable, ses ingrédients et leurs sources de drop te disent si le craft bat l'achat sur ton serveur. Garde les pages de ressources ouvertes pendant le farm : les taux sont par monstre, tu choisis la cible qui rapporte vraiment.</p>

<p><em>Il te manque un ingrédient là, tout de suite ? <a href="/encyclopedia/">Cherche-le dans l'encyclopédie</a> et vois qui le droppe.</em></p>
''',
            },
            'es': {
                'title': 'Fabricación y oficios en Dofus, versión por versión',
                'desc': "De dónde sale una receta, qué oficio la fabrica y dónde caen los ingredientes: cómo planificar una fabricación con la enciclopedia, en cada versión de Dofus.",
                'lead': "Fabricar parece sencillo hasta que falta un ingrediente en el peor momento. Así se planifica una fabricación desde la página del objeto hasta los monstruos que de verdad vas a cazar.",
                'body': '''
<h2>Empieza por el objeto, no por la receta</h2>
<p>Abre cualquier objeto fabricable en la <a href="/encyclopedia/">enciclopedia</a>: la receta está en su página, con el oficio que la fabrica y, cuando el juego lo define, el nivel que exige. Las recetas de bancos de trabajo especiales que ningún oficio de jugador puede aprender simplemente no muestran línea de oficio: es el dato del juego, no un descuido.</p>

<h2>Cada ingrediente está a un clic</h2>
<p>Cada ingrediente de una receta lleva a su propia página de recurso: qué más sirve para fabricar y qué monstruos lo sueltan con sus tasas. Eso convierte una lista de la compra en un plan de caza: si el recurso cae de un monstruo farmeable, decides entre comprar o cazar con números reales en la mano.</p>

<h2>Los oficios cambian según la versión</h2>
<p>El oficio detrás de una receta no cuenta la misma historia en todas partes. El Dofus moderno fusionó los antiguos oficios de forja, así que una receta de espada pertenece al Herrero unificado. Dofus Retro (1.29) vive antes de esa fusión: la enciclopedia muestra los oficios de la época, como Forjador de Espadas, y las recetas no llevan nivel requerido porque los datos de 1.29 no lo definen. Dofus Touch tiene su propio conjunto de oficios, a medio camino. La herramienta lee los archivos de juego de cada versión: lo que ves corresponde a lo que tu versión realmente juega.</p>

<h2>Los recursos también se buscan</h2>
<p>La búsqueda de la enciclopedia no se queda en el equipo: escribe el nombre de un recurso y aterrizas directamente en su página, en cualquiera de los cinco idiomas del sitio, con o sin acentos. Desde ahí, la lista «&nbsp;Sirve para fabricar&nbsp;» responde la pregunta inversa: ¿vale la pena guardar esto que tengo en el banco?</p>

<h2>Planificar una fabricación para un build</h2>
<p>El bucle práctico: genera tu build, abre los objetos que eligió el optimizador y mira sus recetas. Si una pieza es fabricable, sus ingredientes y sus fuentes de drop te dicen si fabricar gana a comprar en tu servidor. Mantén abiertas las páginas de recursos mientras farmeas: las tasas son por monstruo, así eliges el objetivo que de verdad compensa.</p>

<p><em>¿Te falta un ingrediente ahora mismo? <a href="/encyclopedia/">Búscalo en la enciclopedia</a> y mira quién lo suelta.</em></p>
''',
            },
            'pt': {
                'title': 'Fabricação e profissões no Dofus, versão por versão',
                'desc': "De onde vem uma receita, qual profissão a fabrica e onde os ingredientes dropam: como planejar uma fabricação com a enciclopédia, em cada versão de Dofus.",
                'lead': "Fabricar parece simples até faltar um ingrediente na pior hora. Veja como planejar uma fabricação da página do item até os monstros que você vai realmente caçar.",
                'body': '''
<h2>Comece pelo item, não pela receita</h2>
<p>Abra qualquer item fabricável na <a href="/encyclopedia/">enciclopédia</a>: a receita está na página dele, com a profissão que a fabrica e, quando o jogo define, o nível exigido. Receitas de bancadas especiais que nenhuma profissão de jogador pode aprender simplesmente não mostram linha de profissão: é o dado do jogo, não um esquecimento.</p>

<h2>Cada ingrediente está a um clique</h2>
<p>Cada ingrediente de uma receita leva à sua própria página de recurso: o que mais ele fabrica e quais monstros o dropam, com as taxas. Isso transforma uma lista de compras em plano de caça: se o recurso cai de um monstro farmável, você decide entre comprar ou caçar com números de verdade.</p>

<h2>As profissões mudam conforme a versão</h2>
<p>A profissão por trás de uma receita não conta a mesma história em todo lugar. O Dofus moderno fundiu as antigas profissões de forja, então uma receita de espada pertence ao Ferreiro unificado. O Dofus Retro (1.29) ainda vive antes dessa fusão: a enciclopédia mostra as profissões da época, como Ferreiro de Espada, e as receitas não trazem nível exigido porque os dados de 1.29 não o definem. O Dofus Touch tem seu próprio conjunto de profissões, no meio do caminho. A ferramenta lê os arquivos de jogo de cada versão: o que você vê corresponde ao que a sua versão realmente joga.</p>

<h2>Recursos também aparecem na busca</h2>
<p>A busca da enciclopédia não para no equipamento: digite o nome de um recurso e você cai direto na página dele, em qualquer um dos cinco idiomas do site, com ou sem acentos. De lá, a lista “Serve para fabricar” responde a pergunta inversa: vale a pena guardar isso que está no meu banco?</p>

<h2>Planejando uma fabricação para um build</h2>
<p>O ciclo prático: gere seu build, abra os itens que o otimizador escolheu e veja as receitas. Se uma peça é fabricável, os ingredientes e as fontes de drop dizem se fabricar vence comprar no seu servidor. Deixe as páginas de recursos abertas enquanto farma: as taxas são por monstro, então você escolhe o alvo que realmente compensa.</p>

<p><em>Faltando um ingrediente agora? <a href="/encyclopedia/">Procure na enciclopédia</a> e veja quem dropa.</em></p>
''',
            },
            'de': {
                'title': 'Handwerk und Berufe in Dofus, Version für Version',
                'desc': "Woher ein Rezept kommt, welcher Beruf es herstellt und wo die Zutaten droppen: So planst du ein Handwerk mit der Enzyklopädie, in jeder Dofus-Version.",
                'lead': "Handwerk wirkt simpel, bis im dümmsten Moment eine Zutat fehlt. So planst du ein Handwerk von der Item-Seite bis zu den Monstern, die du wirklich jagen wirst.",
                'body': '''
<h2>Beim Item anfangen, nicht beim Rezept</h2>
<p>Öffne ein beliebiges herstellbares Item in der <a href="/encyclopedia/">Enzyklopädie</a>: Das Rezept steht direkt auf seiner Seite, mit dem Beruf, der es herstellt, und, wo das Spiel eine definiert, der verlangten Stufe. Rezepte spezieller Werkbänke, die kein Spielerberuf lernen kann, zeigen schlicht keine Berufszeile: Das sind die Spieldaten selbst, keine Lücke.</p>

<h2>Jede Zutat ist einen Klick entfernt</h2>
<p>Jede Zutat eines Rezepts führt zu ihrer eigenen Ressourcen-Seite: wofür sie sonst noch gebraucht wird und welche Monster sie mit welchen Raten fallen lassen. Genau das macht aus einer Einkaufsliste einen Jagdplan: Droppt die Ressource bei einem farmbaren Monster, entscheidest du mit echten Zahlen, ob du kaufst oder jagst.</p>

<h2>Berufe unterscheiden sich je nach Version</h2>
<p>Der Beruf hinter einem Rezept erzählt nicht überall dieselbe Geschichte. Das moderne Dofus hat die alten Schmiedeberufe zusammengelegt, ein Schwertrezept gehört also zum vereinten Schmied. Dofus Retro (1.29) lebt noch vor dieser Fusion: Die Enzyklopädie zeigt dort die zeitgenössischen Berufe wie Schwertschmied, und Rezepte tragen keine Mindeststufe, weil die 1.29-Daten keine definieren. Dofus Touch hat seinen eigenen Berufssatz dazwischen. Das Tool liest die Spieldateien jeder Version: Was du siehst, entspricht dem, was deine Version wirklich spielt.</p>

<h2>Auch Ressourcen sind durchsuchbar</h2>
<p>Die Enzyklopädie-Suche endet nicht beim Equipment: Tippe einen Ressourcennamen und du landest direkt auf ihrer Seite, in jeder der fünf Sprachen der Seite, Akzente optional. Von dort beantwortet die Liste „Wird gebraucht für“ die umgekehrte Frage: Lohnt es sich, das Zeug in meiner Bank zu behalten?</p>

<h2>Ein Handwerk für einen Build planen</h2>
<p>Der praktische Ablauf: Erzeuge deinen Build, öffne die Items, die der Optimierer gewählt hat, und prüfe ihre Rezepte. Ist ein Teil herstellbar, sagen dir die Zutaten und ihre Drop-Quellen, ob Herstellen auf deinem Server das Kaufen schlägt. Lass die Ressourcen-Seiten beim Farmen offen: Die Raten gelten pro Monster, du wählst also das Ziel, das sich wirklich lohnt.</p>

<p><em>Fehlt dir gerade eine Zutat? <a href="/encyclopedia/">Such sie in der Enzyklopädie</a> und sieh, wer sie droppt.</em></p>
''',
            },
        },
    },
    # ------------------------------------------------------------------ #
    'choosing-your-class': {
        'published': '2026-07-10',
        'i18n': {
            'en': {
                'title': 'Choosing your class in Dofus, version by version',
                'desc': "Iop or Cra, Retro or Touch: why the best class depends on the Dofus version you play, and how to audition a class with an optimized build first.",
                'lead': "Most class guides open with a tier list. This one opens with a warning: the best class depends on which Dofus you play, and the same name rarely plays the same way twice.",
                'body': '''
<h2>Pick a role, not a rank</h2>
<p>Tier lists age badly; roles do not. Decide what you want to be doing turn after turn: hitting from range (Cra), bursting in melee (Iop), healing and shielding (Eniripsa), locking the map down (Feca), trading your own life for damage (Sacrier), or playing dirty with traps and invisibility (Sram). You will spend hundreds of hours in that role, so start from what you enjoy, then check how your version treats it.</p>

<h2>The same class is not the same game</h2>
<p>Kits, spells and balance differ across <a href="/guides/versions-explained/">Dofus versions</a>. Dofus Retro (1.29) is the extreme case: era gear is rigid, vitality and wisdom carry enormous weight, and the classic Sacrier is played as a nearly unkillable vitality sponge rather than a damage dealer. Dofus Touch froze its own branch of the game and balances it separately, so some classes shine there on paths that no longer exist elsewhere. Dofus 3 rebalances regularly, which keeps the modern meta moving. If a friend swears by a class, ask which version they play before copying them.</p>

<h2>The element is half the choice</h2>
<p>Inside one class, the real fork is the element path: a fire build and an air build of the same class gear completely differently and often play differently too. Whether to stay mono-element or split is its own topic, covered in <a href="/guides/mono-vs-multi-element/">mono vs multi element</a>. When in doubt, pick the path your version's gear actually supports at your level: that is usually the constraint that decides.</p>

<h2>Let the optimizer absorb the decision</h2>
<p>This is where the tool does the heavy lifting: when you <a href="/setup/">create a build</a>, the Fashionista weights stats for your class, your element and your exact game version, because a stat that wins fights in one version can be dead weight in another. Style presets (glass cannon, tanky, balanced) tilt those weights toward how you want to play, and <a href="/guides/tuning-your-weights/">you can retune everything</a> once you know your own priorities.</p>

<h2>Audition your shortlist</h2>
<p>Builds are free and take a minute. Shortlist two or three classes, generate a build for each at the level you actually play, and <a href="/guides/comparing-builds/">compare the results side by side</a>. Seeing what each class realistically wears and reaches at your level answers the question better than any ranking written for someone else's version.</p>

<p><em>Undecided? <a href="/setup/">Start a build</a> for each candidate and let the sets argue for them.</em></p>
''',
            },
            'fr': {
                'title': 'Choisir sa classe sur Dofus, version par version',
                'desc': "Iop ou Crâ, Retro ou Touch : la meilleure classe dépend de la version de Dofus que tu joues. Comment auditionner une classe avec un build optimisé.",
                'lead': "La plupart des guides de classes commencent par une tier list. Celui-ci commence par un avertissement : la meilleure classe dépend du Dofus que tu joues, et le même nom se joue rarement deux fois pareil.",
                'body': '''
<h2>Choisis un rôle, pas un rang</h2>
<p>Les tier lists vieillissent mal ; les rôles, non. Décide ce que tu veux faire tour après tour : frapper à distance (Crâ), exploser au corps à corps (Iop), soigner et protéger (Eniripsa), verrouiller la carte (Feca), échanger ta vie contre des dégâts (Sacrieur), ou jouer sale avec pièges et invisibilité (Sram). Tu passeras des centaines d'heures dans ce rôle : pars de ce qui t'amuse, puis regarde comment ta version le traite.</p>

<h2>La même classe n'est pas le même jeu</h2>
<p>Kits, sorts et équilibrage changent selon les <a href="/guides/versions-explained/">versions de Dofus</a>. Dofus Retro (1.29) est le cas extrême : l'équipement d'époque est rigide, la vitalité et la sagesse pèsent énormément, et le Sacrieur classique s'y joue en éponge de vitalité quasi intuable plutôt qu'en attaquant. Dofus Touch a gelé sa propre branche du jeu et l'équilibre séparément : certaines classes y brillent sur des voies qui n'existent plus ailleurs. Dofus 3 rééquilibre régulièrement, ce qui fait bouger la méta moderne. Si un ami ne jure que par une classe, demande-lui d'abord sa version avant de le copier.</p>

<h2>L'élément est la moitié du choix</h2>
<p>Au sein d'une classe, la vraie bifurcation est la voie élémentaire : un build feu et un build air de la même classe s'équipent tout autrement et se jouent souvent différemment. Rester mono-élément ou se répartir est un sujet à part entière, traité dans <a href="/guides/mono-vs-multi-element/">mono ou multi élément</a>. Dans le doute, prends la voie que l'équipement de ta version soutient vraiment à ton niveau : c'est presque toujours la contrainte qui tranche.</p>

<h2>Laisse l'optimiseur absorber la décision</h2>
<p>C'est là que l'outil fait le gros du travail : quand tu <a href="/setup/">crées un build</a>, Dofus Fashionista pondère les stats pour ta classe, ton élément et ta version exacte du jeu, parce qu'une stat qui gagne des combats dans une version peut être du poids mort dans une autre. Les styles prédéfinis (glass cannon, tanky, équilibré) inclinent ces poids vers ta façon de jouer, et <a href="/guides/tuning-your-weights/">tout se réajuste</a> quand tu connais tes priorités.</p>

<h2>Auditionne ta short-list</h2>
<p>Les builds sont gratuits et prennent une minute. Retiens deux ou trois classes, génère un build pour chacune au niveau que tu joues vraiment, et <a href="/guides/comparing-builds/">compare les résultats côte à côte</a>. Voir ce que chaque classe porte et atteint réellement à ton niveau répond mieux à la question que n'importe quel classement écrit pour la version de quelqu'un d'autre.</p>

<p><em>Indécis ? <a href="/setup/">Crée un build</a> par candidate et laisse les panoplies plaider.</em></p>
''',
            },
            'es': {
                'title': 'Elegir tu clase en Dofus, versión por versión',
                'desc': "Yopuka u Ocra, Retro o Touch: por qué la mejor clase depende de la versión de Dofus que juegas, y cómo probar una clase con un build optimizado antes.",
                'lead': "La mayoría de las guías de clases empiezan con una tier list. Esta empieza con una advertencia: la mejor clase depende de qué Dofus juegas, y el mismo nombre rara vez se juega igual dos veces.",
                'body': '''
<h2>Elige un rol, no un puesto</h2>
<p>Las tier lists envejecen mal; los roles, no. Decide qué quieres hacer turno tras turno: golpear a distancia (Ocra), reventar en cuerpo a cuerpo (Yopuka), curar y proteger (Aniripsa), bloquear el mapa (Feca), cambiar tu propia vida por daño (Sacrógrito) o jugar sucio con trampas e invisibilidad (Sram). Vas a pasar cientos de horas en ese rol: parte de lo que te divierte y luego mira cómo lo trata tu versión.</p>

<h2>La misma clase no es el mismo juego</h2>
<p>Kits, hechizos y equilibrio cambian según la <a href="/guides/versions-explained/">versión de Dofus</a>. Dofus Retro (1.29) es el caso extremo: el equipo de la época es rígido, la vitalidad y la sabiduría pesan muchísimo, y el Sacrógrito clásico se juega como una esponja de vitalidad casi inmatable, no como atacante. Dofus Touch congeló su propia rama del juego y la equilibra por separado: algunas clases brillan allí por caminos que ya no existen en otras versiones. Dofus 3 reequilibra con regularidad, así que la meta moderna no deja de moverse. Si un amigo jura por una clase, pregúntale primero qué versión juega antes de copiarle.</p>

<h2>El elemento es la mitad de la elección</h2>
<p>Dentro de una clase, la bifurcación real es la vía elemental: un build de fuego y uno de aire de la misma clase se equipan de forma totalmente distinta y a menudo también se juegan distinto. Quedarse mono elemento o repartirse es un tema aparte, tratado en <a href="/guides/mono-vs-multi-element/">mono o multi elemento</a>. Ante la duda, elige la vía que el equipo de tu versión realmente sostiene a tu nivel: esa suele ser la restricción que decide.</p>

<h2>Deja que el optimizador absorba la decisión</h2>
<p>Aquí es donde la herramienta hace el trabajo pesado: cuando <a href="/setup/">creas un build</a>, Dofus Fashionista pondera las características para tu clase, tu elemento y tu versión exacta del juego, porque una característica que gana combates en una versión puede ser peso muerto en otra. Los estilos predefinidos (cañón de cristal, tanque, equilibrado) inclinan esos pesos hacia tu forma de jugar, y <a href="/guides/tuning-your-weights/">todo se puede reajustar</a> cuando conozcas tus prioridades.</p>

<h2>Haz una audición a tu lista corta</h2>
<p>Los builds son gratis y toman un minuto. Preselecciona dos o tres clases, genera un build para cada una al nivel que realmente juegas y <a href="/guides/comparing-builds/">compara los resultados lado a lado</a>. Ver lo que cada clase lleva y alcanza de verdad a tu nivel responde mejor la pregunta que cualquier ranking escrito para la versión de otro.</p>

<p><em>¿Indeciso? <a href="/setup/">Crea un build</a> por candidata y deja que los sets aboguen por ellas.</em></p>
''',
            },
            'pt': {
                'title': 'Escolhendo sua classe no Dofus, versão por versão',
                'desc': "Iop ou Cra, Retro ou Touch: por que a melhor classe depende da versão de Dofus que você joga, e como testar uma classe com um build otimizado antes.",
                'lead': "A maioria dos guias de classe abre com uma tier list. Este abre com um aviso: a melhor classe depende de qual Dofus você joga, e o mesmo nome raramente se joga igual duas vezes.",
                'body': '''
<h2>Escolha um papel, não uma posição</h2>
<p>Tier lists envelhecem mal; papéis, não. Decida o que você quer fazer turno após turno: atacar de longe (Cra), explodir no corpo a corpo (Iop), curar e proteger (Eniripsa), travar o mapa (Feca), trocar a própria vida por dano (Sacrier) ou jogar sujo com armadilhas e invisibilidade (Sram). Você vai passar centenas de horas nesse papel: parta do que te diverte e depois veja como a sua versão o trata.</p>

<h2>A mesma classe não é o mesmo jogo</h2>
<p>Kits, feitiços e balanceamento mudam conforme a <a href="/guides/versions-explained/">versão de Dofus</a>. Dofus Retro (1.29) é o caso extremo: o equipamento da época é rígido, vitalidade e sabedoria pesam muito, e o Sacrier clássico se joga como uma esponja de vitalidade quase imortal, não como atacante. Dofus Touch congelou o próprio ramo do jogo e o balanceia em separado: algumas classes brilham lá por caminhos que já não existem em outras versões. Dofus 3 rebalanceia com frequência, então a meta moderna segue mudando. Se um amigo jura por uma classe, pergunte primeiro qual versão ele joga antes de copiar.</p>

<h2>O elemento é metade da escolha</h2>
<p>Dentro de uma classe, a bifurcação real é a via elemental: um build de fogo e um de ar da mesma classe se equipam de forma totalmente diferente e muitas vezes também se jogam diferente. Ficar mono elemento ou dividir é assunto próprio, tratado em <a href="/guides/mono-vs-multi-element/">mono ou multi elemento</a>. Na dúvida, escolha a via que o equipamento da sua versão realmente sustenta no seu nível: essa costuma ser a restrição que decide.</p>

<h2>Deixe o otimizador absorver a decisão</h2>
<p>É aqui que a ferramenta faz o trabalho pesado: quando você <a href="/setup/">cria um build</a>, o Fashionista pondera os atributos para a sua classe, o seu elemento e a sua versão exata do jogo, porque um atributo que ganha lutas numa versão pode ser peso morto em outra. Os estilos predefinidos (glass cannon, tanque, equilibrado) inclinam esses pesos para o seu jeito de jogar, e <a href="/guides/tuning-your-weights/">tudo pode ser reajustado</a> quando você conhecer as suas prioridades.</p>

<h2>Faça um teste com sua lista curta</h2>
<p>Builds são grátis e levam um minuto. Selecione duas ou três classes, gere um build para cada uma no nível que você realmente joga e <a href="/guides/comparing-builds/">compare os resultados lado a lado</a>. Ver o que cada classe realmente veste e alcança no seu nível responde melhor à pergunta do que qualquer ranking escrito para a versão de outra pessoa.</p>

<p><em>Indeciso? <a href="/setup/">Crie um build</a> por candidata e deixe os sets defenderem cada uma.</em></p>
''',
            },
            'de': {
                'title': 'Die Klassenwahl in Dofus, Version für Version',
                'desc': "Iop oder Crâ, Retro oder Touch: warum die beste Klasse von deiner Dofus-Version abhängt, und wie du eine Klasse erst mit einem optimierten Build testest.",
                'lead': "Die meisten Klassenguides beginnen mit einer Tierlist. Dieser beginnt mit einer Warnung: Die beste Klasse hängt davon ab, welches Dofus du spielst, und derselbe Name spielt sich selten zweimal gleich.",
                'body': '''
<h2>Wähle eine Rolle, keinen Rang</h2>
<p>Tierlists altern schlecht; Rollen nicht. Entscheide, was du Runde um Runde tun willst: aus der Distanz treffen (Crâ), im Nahkampf explodieren (Iop), heilen und schützen (Eniripsa), die Karte verriegeln (Féca), das eigene Leben gegen Schaden tauschen (Sacrieur) oder mit Fallen und Unsichtbarkeit tricksen (Sram). In dieser Rolle wirst du Hunderte Stunden verbringen: Geh von dem aus, was dir Spaß macht, und schau dann, wie deine Version sie behandelt.</p>

<h2>Dieselbe Klasse ist nicht dasselbe Spiel</h2>
<p>Ausrüstung, Zauber und Balancing unterscheiden sich je nach <a href="/guides/versions-explained/">Dofus-Version</a>. Dofus Retro (1.29) ist der Extremfall: Die Ausrüstung der Ära ist starr, Vitalität und Weisheit wiegen enorm, und der klassische Sacrieur wird als kaum totzukriegender Vitalitätsschwamm gespielt, nicht als Schadensklasse. Dofus Touch hat seinen eigenen Zweig des Spiels eingefroren und balanciert ihn separat: Manche Klassen glänzen dort auf Wegen, die es anderswo nicht mehr gibt. Dofus 3 balanciert regelmäßig nach, die moderne Meta bleibt also in Bewegung. Wenn ein Freund auf eine Klasse schwört, frag zuerst, welche Version er spielt, bevor du ihn kopierst.</p>

<h2>Das Element ist die halbe Entscheidung</h2>
<p>Innerhalb einer Klasse ist die echte Weggabelung der Elementarpfad: Ein Feuer-Build und ein Luft-Build derselben Klasse rüsten sich völlig anders aus und spielen sich oft auch anders. Ob mono oder verteilt, ist ein eigenes Thema und wird in <a href="/guides/mono-vs-multi-element/">Mono oder Multi Element</a> behandelt. Im Zweifel nimm den Pfad, den die Ausrüstung deiner Version auf deiner Stufe wirklich trägt: Das ist meist die Einschränkung, die entscheidet.</p>

<h2>Lass den Optimierer die Entscheidung abfedern</h2>
<p>Hier übernimmt das Werkzeug die schwere Arbeit: Wenn du <a href="/setup/">einen Build erstellst</a>, gewichtet der Fashionista die Werte für deine Klasse, dein Element und deine exakte Spielversion, denn ein Wert, der in einer Version Kämpfe gewinnt, kann in einer anderen totes Gewicht sein. Stil-Presets (Glaskanone, tanky, ausgewogen) neigen diese Gewichte zu deiner Spielweise, und <a href="/guides/tuning-your-weights/">alles lässt sich nachjustieren</a>, sobald du deine Prioritäten kennst.</p>

<h2>Lass deine Favoriten vorspielen</h2>
<p>Builds sind kostenlos und dauern eine Minute. Nimm zwei oder drei Klassen in die engere Wahl, erzeuge für jede einen Build auf der Stufe, die du wirklich spielst, und <a href="/guides/comparing-builds/">vergleiche die Ergebnisse nebeneinander</a>. Zu sehen, was jede Klasse auf deiner Stufe realistisch trägt und erreicht, beantwortet die Frage besser als jedes Ranking, das für die Version von jemand anderem geschrieben wurde.</p>

<p><em>Unentschlossen? <a href="/setup/">Erstell pro Kandidatin einen Build</a> und lass die Sets für sie sprechen.</em></p>
''',
            },
        },
    },
    # ------------------------------------------------------------------ #
    'beginner-mistakes': {
        'published': '2026-07-22',
        'i18n': {
            'en': {
                'title': 'Six beginner mistakes that quietly ruin your builds',
                'desc': "Most bad builds die one of the same six deaths: stat greed, ignored AP, dream items, wasted vitality... How to spot each trap and dodge it with the optimizer.",
                'lead': "Most bad builds don't fail in some exotic way. They die one of the same six deaths, and every one of them is avoidable before it costs you a single kama.",
                'body': '''
<h2>1. Chasing the biggest totals</h2>
<p>A set with +900 total stats in things you don't use loses to one with +600 in exactly the right places. The optimizer maximizes whatever you tell it to value, so the classic beginner move is to leave every slider high and get back a build that is impressively mediocre at everything. Decide what actually wins your fights and say so. That is the whole craft of <a href="/guides/tuning-your-weights/">setting your weights</a>.</p>

<h2>2. Optimizing damage before AP and MP</h2>
<p>Damage feels like the goal, but action points and movement points decide what you can even do in a turn. An extra spell cast beats a slightly bigger hit almost every time. Set your AP and MP targets first, as hard requirements rather than wishes, then let the tool squeeze the most damage out of what's left. If you're not sure what each stat is even for, the <a href="/guides/stats-explained/">stats guide</a> ranks them honestly.</p>

<h2>3. Building around items you'll never afford</h2>
<p>The mathematically perfect set is worthless if it costs three years of farming. When the suggestion includes something outside your budget, don't screenshot it and sigh: <strong>forbid</strong> the item and tailor again, and the optimizer will find the best set that exists without it. A build you can actually equip this week beats a museum piece. The full workflow is in <a href="/guides/understanding-your-solution/">understanding your solution</a>.</p>

<h2>4. Overpaying for vitality</h2>
<p>Raw HP is the most reassuring number on the sheet, which is exactly why it gets overvalued. Vitality doesn't remove your enemies, it only lets you lose more slowly, unless soaking hits is genuinely your job. Weight it for the content you play: higher when enemies focus you and nobody heals you, lower when you sit at range or a healer has your back. If your damage output is anemic, no amount of HP fixes that.</p>

<h2>5. Splashing every element at once</h2>
<p>Items can rarely be the best in four elements at the same time, so every element you add dilutes the others. Mono-element builds hit harder in their lane; multi-element buys flexibility at a real price and usually needs higher-end gear to work. Pick deliberately, not by accident: the trade-offs are laid out in <a href="/guides/mono-vs-multi-element/">mono versus multi element</a>.</p>

<h2>6. Copying a build from another version</h2>
<p>[[versions:prose]] are [[versions:count]] different games. An item that is core in one may not exist in another, or exists with different stats, and the rules around scrolls and characteristics differ too. A build guide written for someone else's version is a trap in yours. Optimize in the version you actually play, and if you're unsure what runs where, see <a href="/guides/versions-explained/">versions explained</a>.</p>

<h2>The setting everyone forgets: your scrolls</h2>
<p>A new build assumes your characteristics are fully scrolled, 100 in each. If your character isn't, the tool is optimizing a slightly richer character than yours: totals, item conditions you meet and the best way to distribute your points all shift. Open your build's characteristics page and set your real scroll state, it takes ten seconds and every suggestion after that fits your actual character.</p>

<h2>What you do not have to worry about</h2>
<p>The game's fussy legality rules are already enforced for you: item conditions are checked before an item is ever suggested, set bonuses are counted properly, and version caps like trophy limits are respected. Your job is taste and honesty about how you play. The arithmetic is covered. If you still want to read an item card like a pro, start with <a href="/guides/reading-an-item/">reading an item</a>.</p>

<p><em>Recognized yourself in one of these? <a href="/quickstart/">Rebuild in two minutes</a> and see what changes.</em></p>
''',
            },
            'fr': {
                'title': 'Six pièges de débutant qui plombent tes stuffs en douce',
                'desc': "Les mauvais stuffs meurent des six mêmes morts : gloutonnerie de stats, PA ignorés, items de rêve, vita surpayée... Comment repérer chaque piège et l'éviter.",
                'lead': "La plupart des mauvais stuffs n'échouent pas de façon exotique. Ils meurent d'une des six mêmes morts, et chacune s'évite avant de te coûter le moindre kama.",
                'body': '''
<h2>1. Courir après les plus gros totaux</h2>
<p>Un stuff à +900 de stats totales dans des trucs que tu n'utilises pas perd contre un stuff à +600 pile aux bons endroits. L'optimiseur maximise ce que tu lui dis de valoriser : le réflexe classique du débutant, c'est de laisser tous les curseurs à fond et de récupérer un stuff remarquablement moyen partout. Décide ce qui gagne vraiment tes combats et dis-le. C'est tout l'art de <a href="/guides/tuning-your-weights/">régler tes poids</a>.</p>

<h2>2. Optimiser les dégâts avant les PA et les PM</h2>
<p>Les dégâts ont l'air d'être le but, mais ce sont les points d'action et de mouvement qui décident de ce que tu peux faire dans un tour. Un sort de plus par tour bat presque toujours un coup un peu plus gros. Fixe d'abord tes objectifs de PA et de PM, comme des exigences dures et pas des souhaits, puis laisse l'outil presser un maximum de dégâts de ce qui reste. Et si tu ne sais pas à quoi sert chaque carac, le <a href="/guides/stats-explained/">guide des stats</a> les classe honnêtement.</p>

<h2>3. Construire autour d'items que tu n'auras jamais</h2>
<p>Le stuff mathématiquement parfait ne vaut rien s'il coûte trois ans de farm. Quand la proposition contient un truc hors budget, ne fais pas une capture d'écran en soupirant : <strong>interdis</strong> l'item et retaille, l'optimiseur trouvera le meilleur stuff qui existe sans lui. Un stuff que tu peux vraiment équiper cette semaine bat une pièce de musée. Tout le déroulé est dans <a href="/guides/understanding-your-solution/">comprendre ta solution</a>.</p>

<h2>4. Surpayer la vitalité</h2>
<p>Les PV bruts sont le chiffre le plus rassurant de la fiche, et c'est exactement pour ça qu'on les surévalue. La vita ne fait pas disparaître tes ennemis, elle te fait juste perdre plus lentement, sauf si encaisser est vraiment ton rôle. Pondère-la selon ton contenu : plus haut quand on te focus et que personne ne te soigne, plus bas quand tu joues à distance ou qu'un soigneur te couvre. Si tes dégâts sont anémiques, aucun total de PV ne rattrapera ça.</p>

<h2>5. Taper dans tous les éléments à la fois</h2>
<p>Un item est rarement le meilleur dans quatre éléments en même temps : chaque élément que tu ajoutes dilue les autres. Le mono-élément tape plus fort dans son couloir ; le multi achète de la souplesse à un vrai prix et demande en général du matos plus haut de gamme pour fonctionner. Choisis exprès, pas par accident : les compromis sont posés dans <a href="/guides/mono-vs-multi-element/">mono ou multi élément</a>.</p>

<h2>6. Copier un build d'une autre version</h2>
<p>[[versions:prose]] sont [[versions:count]] jeux différents. Un item central dans l'un peut ne pas exister dans l'autre, ou exister avec d'autres stats, et les règles de parchotage et de caracs changent aussi. Un guide de build écrit pour la version de quelqu'un d'autre est un piège dans la tienne. Optimise dans la version que tu joues vraiment, et si tu ne sais plus qui joue quoi, va voir <a href="/guides/versions-explained/">les versions expliquées</a>.</p>

<h2>Le réglage que tout le monde oublie : tes parchemins</h2>
<p>Un nouveau build suppose tes caracs parchotées à fond, 100 partout. Si ton perso ne l'est pas, l'outil optimise un personnage un peu plus riche que le tien : les totaux, les conditions d'items que tu remplis et la meilleure répartition de tes points bougent tous. Ouvre la page caractéristiques de ton build et mets ton vrai parchotage, ça prend dix secondes et toutes les propositions suivantes collent à ton vrai perso.</p>

<h2>Ce dont tu n'as pas à te soucier</h2>
<p>Les règles tatillonnes du jeu sont déjà appliquées pour toi : les conditions d'items sont vérifiées avant même qu'un item soit proposé, les bonus de panoplie sont comptés proprement, et les plafonds de version comme les limites de trophées sont respectés. Ton boulot, c'est le goût et l'honnêteté sur ta façon de jouer. L'arithmétique est couverte. Et si tu veux quand même lire une fiche d'item comme un pro, commence par <a href="/guides/reading-an-item/">lire un item</a>.</p>

<p><em>Tu t'es reconnu dans un de ces pièges ? <a href="/quickstart/">Refais ton build en deux minutes</a> et regarde ce qui change.</em></p>
''',
            },
            'es': {
                'title': 'Seis errores de novato que arruinan tus builds sin avisar',
                'desc': "Los builds malos mueren de las mismas seis muertes: avaricia de características, PA ignorados, objetos soñados, vitalidad sobrepagada... Cómo esquivarlas.",
                'lead': "La mayoría de los builds malos no fallan de forma exótica. Mueren de una de las mismas seis muertes, y todas se pueden evitar antes de que te cuesten una sola kama.",
                'body': '''
<h2>1. Perseguir los totales más grandes</h2>
<p>Un set con +900 características totales en cosas que no usas pierde contra uno con +600 justo donde importa. El optimizador maximiza lo que tú le digas que valore: el clásico movimiento de novato es dejar todos los deslizadores altos y recibir un build impresionantemente mediocre en todo. Decide qué gana de verdad tus combates y dilo. Ese es todo el arte de <a href="/guides/tuning-your-weights/">ajustar tus pesos</a>.</p>

<h2>2. Optimizar el daño antes que los PA y los PM</h2>
<p>El daño parece la meta, pero los puntos de acción y de movimiento deciden qué puedes hacer siquiera en un turno. Un hechizo más casi siempre gana a un golpe un poco más grande. Fija primero tus objetivos de PA y PM, como requisitos duros y no como deseos, y deja que la herramienta exprima el máximo daño de lo que quede. Y si no tienes claro para qué sirve cada característica, la <a href="/guides/stats-explained/">guía de características</a> las ordena con honestidad.</p>

<h2>3. Construir alrededor de objetos que nunca tendrás</h2>
<p>El set matemáticamente perfecto no vale nada si cuesta tres años de farmeo. Cuando la sugerencia incluya algo fuera de tu presupuesto, no hagas una captura y suspires: <strong>prohíbe</strong> el objeto y vuelve a optimizar, y el optimizador encontrará el mejor set que exista sin él. Un build que puedas equipar esta semana gana a una pieza de museo. El flujo completo está en <a href="/guides/understanding-your-solution/">entender tu solución</a>.</p>

<h2>4. Pagar de más por la vitalidad</h2>
<p>Los PdV brutos son el número más tranquilizador de la ficha, y justo por eso se sobrevaloran. La vitalidad no elimina a tus enemigos, solo te deja perder más despacio, salvo que aguantar golpes sea de verdad tu papel. Pondérala según tu contenido: más alta cuando te enfocan y nadie te cura, más baja cuando juegas a distancia o un sanador te cubre. Si tu daño es anémico, ninguna cantidad de PdV lo arregla.</p>

<h2>5. Repartirte entre todos los elementos a la vez</h2>
<p>Un objeto rara vez es el mejor en cuatro elementos al mismo tiempo: cada elemento que añades diluye los demás. El mono elemento pega más fuerte en su carril; el multi compra flexibilidad a un precio real y suele exigir equipo de gama más alta para funcionar. Elige a propósito, no por accidente: los pros y contras están en <a href="/guides/mono-vs-multi-element/">mono contra multi elemento</a>.</p>

<h2>6. Copiar un build de otra versión</h2>
<p>[[versions:prose]] son [[versions:count]] juegos distintos. Un objeto central en uno puede no existir en otro, o existir con otras características, y las reglas de pergaminos y características también cambian. Una guía de build escrita para la versión de otro es una trampa en la tuya. Optimiza en la versión que juegas de verdad, y si no sabes qué corre dónde, mira <a href="/guides/versions-explained/">las versiones explicadas</a>.</p>

<h2>El ajuste que todo el mundo olvida: tus pergaminos</h2>
<p>Un build nuevo asume tus características pergamineadas al máximo, 100 en cada una. Si tu personaje no lo está, la herramienta optimiza un personaje algo más rico que el tuyo: los totales, las condiciones de objetos que cumples y la mejor forma de repartir tus puntos se mueven. Abre la página de características de tu build y pon tu estado real de pergaminos, tarda diez segundos y todas las sugerencias siguientes encajarán con tu personaje real.</p>

<h2>De qué no tienes que preocuparte</h2>
<p>Las reglas quisquillosas del juego ya se aplican por ti: las condiciones de los objetos se comprueban antes de sugerirte nada, los bonus de set se cuentan bien y los topes por versión, como los límites de trofeos, se respetan. Tu trabajo es el criterio y la honestidad sobre cómo juegas. La aritmética está cubierta. Y si aun así quieres leer una ficha de objeto como un pro, empieza por <a href="/guides/reading-an-item/">leer un objeto</a>.</p>

<p><em>¿Te has reconocido en alguna de estas trampas? <a href="/quickstart/">Rehaz tu build en dos minutos</a> y mira qué cambia.</em></p>
''',
            },
            'pt': {
                'title': 'Seis erros de iniciante que estragam seus builds em silêncio',
                'desc': "Builds ruins morrem das mesmas seis mortes: ganância de atributos, PA ignorados, itens dos sonhos, vitalidade cara demais... Como ver cada armadilha e desviar.",
                'lead': "A maioria dos builds ruins não falha de um jeito exótico. Eles morrem de uma das mesmas seis mortes, e todas dá para evitar antes que custem uma única kama.",
                'body': '''
<h2>1. Correr atrás dos maiores totais</h2>
<p>Um set com +900 em atributos no total, mas em coisas que você não usa perde para um com +600 exatamente nos lugares certos. O otimizador maximiza o que você mandar ele valorizar: o clássico movimento de iniciante é deixar todos os controles no alto e receber um build impressionantemente mediano em tudo. Decida o que ganha de verdade as suas lutas e diga isso. Essa é toda a arte de <a href="/guides/tuning-your-weights/">ajustar seus pesos</a>.</p>

<h2>2. Otimizar o dano antes dos PA e PM</h2>
<p>O dano parece ser a meta, mas são os pontos de ação e de movimento que decidem o que você consegue sequer fazer num turno. Um feitiço a mais quase sempre vale mais que um golpe um pouco maior. Defina primeiro suas metas de PA e PM, como exigências duras e não desejos, e deixe a ferramenta espremer o máximo de dano do que sobrar. E se você não sabe para que serve cada atributo, o <a href="/guides/stats-explained/">guia de características</a> as classifica com honestidade.</p>

<h2>3. Construir em volta de itens que você nunca vai ter</h2>
<p>O set matematicamente perfeito não vale nada se custa três anos de farm. Quando a sugestão incluir algo fora do seu orçamento, não tire print suspirando: <strong>proíba</strong> o item e otimize de novo, e o otimizador vai achar o melhor set que existe sem ele. Um build que você consegue equipar esta semana ganha de uma peça de museu. O fluxo completo está em <a href="/guides/understanding-your-solution/">entendendo sua solução</a>.</p>

<h2>4. Pagar caro demais pela vitalidade</h2>
<p>PV bruto é o número mais reconfortante da ficha, e é exatamente por isso que ele é supervalorizado. Vitalidade não elimina seus inimigos, só deixa você perder mais devagar, a menos que aguentar pancada seja de fato o seu papel. Dê a ela um peso honesto para o seu conteúdo: mais alto quando focam você e ninguém cura, mais baixo quando você joga de longe ou um curandeiro te cobre. Se o seu dano é anêmico, nenhuma quantidade de PV resolve.</p>

<h2>5. Espalhar em todos os elementos ao mesmo tempo</h2>
<p>Um item raramente é o melhor em quatro elementos ao mesmo tempo: cada elemento que você adiciona dilui os outros. Mono elemento bate mais forte na própria pista; multi compra flexibilidade por um preço real e costuma exigir equipamento de nível mais alto para funcionar. Escolha de propósito, não por acidente: os prós e contras estão em <a href="/guides/mono-vs-multi-element/">mono contra multi elemento</a>.</p>

<h2>6. Copiar um build de outra versão</h2>
<p>[[versions:prose]] são [[versions:count]] jogos diferentes. Um item central em um pode nem existir no outro, ou existir com outros atributos, e as regras de pergaminhos e características também mudam. Um guia de build escrito para a versão de outra pessoa é uma armadilha na sua. Otimize na versão que você joga de verdade, e se não souber o que roda onde, veja <a href="/guides/versions-explained/">as versões explicadas</a>.</p>

<h2>O ajuste que todo mundo esquece: seus pergaminhos</h2>
<p>Um build novo assume suas características totalmente pergaminhadas, 100 em cada. Se o seu personagem não está, a ferramenta otimiza um personagem um pouco mais rico que o seu: os totais, as condições de itens que você cumpre e a melhor distribuição dos seus pontos mudam. Abra a página de características do seu build e coloque seu estado real de pergaminhos, leva dez segundos e todas as sugestões seguintes vão servir no seu personagem de verdade.</p>

<h2>Com o que você não precisa se preocupar</h2>
<p>A ferramenta já aplica as regras do jogo por você: as condições dos itens são verificadas antes de qualquer sugestão, os bônus de conjunto são contados direito e os tetos por versão, como os limites de troféus, são respeitados. O seu trabalho é gosto e honestidade sobre como você joga. A aritmética está coberta. E se ainda quiser ler a ficha de um item como um pro, comece por <a href="/guides/reading-an-item/">lendo um item</a>.</p>

<p><em>Se reconheceu em alguma dessas armadilhas? <a href="/quickstart/">Refaça seu build em dois minutos</a> e veja o que muda.</em></p>
''',
            },
            'de': {
                'title': 'Sechs Anfängerfehler, die deinen Build leise ruinieren',
                'desc': "Schlechte Builds sterben einen von sechs immer gleichen Toden: Wertegier, ignorierte AP, Traum-Items, überbezahlte Vitalität... So erkennst du jede Falle.",
                'lead': "Die meisten schlechten Builds scheitern nicht auf exotische Weise. Sie sterben einen von sechs immer gleichen Toden, und jeder davon lässt sich vermeiden, bevor er dich auch nur eine Kama kostet.",
                'body': '''
<h2>1. Den größten Summen hinterherjagen</h2>
<p>Ein Set mit +900 Gesamtwerten in Dingen, die du nicht nutzt, verliert gegen eines mit +600 genau an den richtigen Stellen. Der Optimierer maximiert, was immer du ihm als wertvoll angibst: Der klassische Anfängerzug ist, alle Regler oben zu lassen und einen Build zurückzubekommen, der beeindruckend mittelmäßig in allem ist. Entscheide, was deine Kämpfe wirklich gewinnt, und sag es. Genau das ist die Kunst beim <a href="/guides/tuning-your-weights/">Einstellen deiner Gewichte</a>.</p>

<h2>2. Schaden optimieren, bevor AP und BP stehen</h2>
<p>Schaden fühlt sich wie das Ziel an, aber Aktions- und Bewegungspunkte entscheiden, was du in einer Runde überhaupt tun kannst. Ein zusätzlicher Zauber schlägt fast immer einen etwas größeren Treffer. Setz zuerst deine AP- und BP-Ziele, als harte Anforderungen statt als Wünsche, und lass das Werkzeug dann aus dem Rest den maximalen Schaden herausquetschen. Und wenn du nicht sicher bist, wofür ein Wert überhaupt gut ist: Der <a href="/guides/stats-explained/">Werte-Guide</a> ordnet sie ehrlich ein.</p>

<h2>3. Um Items bauen, die du nie haben wirst</h2>
<p>Das mathematisch perfekte Set ist wertlos, wenn es drei Jahre Farmen kostet. Wenn der Vorschlag etwas außerhalb deines Budgets enthält, mach keinen Screenshot und seufz: <strong>Verbiete</strong> das Item und optimiere neu, und der Optimierer findet das beste Set, das es ohne dieses Item gibt. Ein Build, den du diese Woche wirklich anziehen kannst, schlägt ein Museumsstück. Der komplette Ablauf steht in <a href="/guides/understanding-your-solution/">deine Lösung verstehen</a>.</p>

<h2>4. Zu viel für Vitalität bezahlen</h2>
<p>Rohe LP sind die beruhigendste Zahl auf dem Bogen, und genau deshalb werden sie überbewertet. Vitalität lässt deine Gegner nicht verschwinden, sie lässt dich nur langsamer verlieren, außer Einstecken ist wirklich deine Aufgabe. Gewichte sie ehrlich für deinen Inhalt: höher, wenn du fokussiert wirst und dich niemand heilt, niedriger, wenn du auf Distanz spielst oder ein Heiler hinter dir steht. Wenn dein Schaden blutleer ist, rettet dich keine LP-Menge.</p>

<h2>5. Auf alle Elemente gleichzeitig setzen</h2>
<p>Ein Item ist selten in vier Elementen gleichzeitig das beste: Jedes Element, das du dazunimmst, verwässert die anderen. Mono-Element schlägt härter in seiner Spur; Multi kauft Flexibilität zu einem echten Preis und braucht meist höherwertige Ausrüstung, um zu funktionieren. Wähle absichtlich, nicht aus Versehen: Die Abwägungen stehen in <a href="/guides/mono-vs-multi-element/">Mono gegen Multi</a>.</p>

<h2>6. Einen Build aus einer anderen Version kopieren</h2>
<p>[[versions:prose]] sind [[versions:count]] verschiedene Spiele. Ein Item, das in einer Version zentral ist, existiert in einer anderen vielleicht gar nicht oder mit anderen Werten, und auch die Regeln für Schriftrollen und Eigenschaften unterscheiden sich. Ein Build-Guide für die Version von jemand anderem ist in deiner eine Falle. Optimiere in der Version, die du wirklich spielst, und wenn du nicht weißt, was wo läuft, schau in <a href="/guides/versions-explained/">die Versionen erklärt</a>.</p>

<h2>Die Einstellung, die alle vergessen: deine Schriftrollen</h2>
<p>Ein neuer Build nimmt an, dass deine Eigenschaften mit Schriftrollen voll gesteigert sind, 100 in jeder. Wenn dein Charakter das nicht ist, optimiert das Werkzeug einen etwas reicheren Charakter als deinen: Die Summen, die Item-Bedingungen, die du erfüllst, und die beste Verteilung deiner Punkte verschieben sich alle. Öffne die Eigenschaften-Seite deines Builds und trag deinen echten Schriftrollen-Stand ein, das dauert zehn Sekunden, und jeder Vorschlag danach passt zu deinem echten Charakter.</p>

<h2>Worum du dich nicht kümmern musst</h2>
<p>Die pingeligen Regeln des Spiels werden schon für dich durchgesetzt: Item-Bedingungen werden geprüft, bevor ein Item überhaupt vorgeschlagen wird, Set-Boni werden richtig gezählt, und Versions-Obergrenzen wie Trophäen-Limits werden eingehalten. Dein Job ist Geschmack und Ehrlichkeit darüber, wie du spielst. Das Rechnen ist abgedeckt. Und wenn du trotzdem eine Item-Karte wie ein Profi lesen willst, fang mit <a href="/guides/reading-an-item/">ein Item lesen</a> an.</p>

<p><em>Dich in einer dieser Fallen wiedererkannt? <a href="/quickstart/">Bau deinen Build in zwei Minuten neu</a> und schau, was sich ändert.</em></p>
''',
            },
        },
    },
    # ------------------------------------------------------------------ #
    'scrolls-and-characteristics': {
        'published': '2026-07-22',
        'i18n': {
            'en': {
                'title': 'Scrolls and characteristics: set your base stats right',
                'desc': "Scrolls raise your base stats for good, and the optimizer assumes you are fully scrolled. How scrolling works, per Dofus version, and why it matters.",
                'lead': "Scrolls quietly change every number the optimizer hands you, and a new build assumes you already have all of them. Getting your scroll setup right is a two-minute job that makes every suggestion fit your real character.",
                'body': '''
<h2>What a scroll actually does</h2>
<p>A scroll (parchemin) permanently raises one base characteristic. Read a Strength scroll and you keep that Strength forever, with no points spent, once per character. Because it is free stat, most players eventually scroll their main characteristics all the way to the cap. That is exactly why the optimizer treats a fully scrolled character as the default starting point.</p>

<h2>The optimizer assumes you are fully scrolled</h2>
<p>A new build starts as if your characteristics are scrolled to the maximum. If yours are not, the tool is optimizing a slightly richer character than the one you actually play: your totals, the <a href="/guides/reading-an-item/">item conditions you meet</a>, and the best way to distribute your points all shift. Open your build's characteristics page and set your real scroll level for each stat. It takes ten seconds, and every suggestion after that fits your actual character.</p>

<h2>The version twist: each Dofus version plays by its own rules</h2>
<p>Scrolling is one of the places the [[versions:count]] versions genuinely differ, so a habit from one can quietly mislead you in another.</p>
<ul>
<li><strong>Modern Dofus (Dofus 3, the beta and Dofus 2) and Dofus Touch:</strong> scrolled points are tracked separately from the points you invest, so your scrolls never make your invested points more expensive. Modern Dofus adopted this in October 2018; Touch uses the same rule.</li>
<li><strong>Dofus Retro (1.29):</strong> the old rule still applies. Scrolls count as ordinary points on the cost curve, so a character scrolled to 100 in a characteristic already pays the expensive tier for its very first invested point. Scrolling there is a real strategic choice, not a free lunch.</li>
<li><strong>How high you can scroll differs too:</strong> 100 in most versions, 101 in Retro, and up to 150 on Touch since the Dedale update.</li>
</ul>
<p>If you are not sure which rules your version follows, the <a href="/guides/versions-explained/">versions guide</a> lays out what makes each one its own game.</p>

<h2>If you have not scrolled yet</h2>
<p>You can still plan around it. Set your real scroll state, build, and the optimizer works with the character you have today rather than an idealized one. Later, when you scroll more, update the number and tailor again: you will often free up invested points and unlock items you could not wear before. Scrolling your main damage characteristic first is the usual advice, but weight it against the content you play, the same way you would <a href="/guides/stats-explained/">value any other stat</a>.</p>

<p><em>Not sure where your character stands? <a href="/setup/">Open your build</a>, set your scrolls and tailor again to see your real build.</em></p>
''',
            },
            'fr': {
                'title': 'Parchemins et caractéristiques : bien régler tes stats de base',
                'desc': "Les parchemins montent tes stats de base à vie, et l'optimiseur te suppose parchoté à fond. Comment ça marche selon la version de Dofus, et pourquoi ça compte.",
                'lead': "Les parchemins changent en douce chaque chiffre que l'outil te donne, et un nouveau build suppose que tu les as déjà tous. Régler ton parchotage, c'est deux minutes qui font coller chaque proposition à ton vrai perso.",
                'body': '''
<h2>Ce que fait vraiment un parchemin</h2>
<p>Un parchemin monte définitivement une caractéristique de base. Tu lis un parchemin de Force et tu gardes cette Force à vie, sans dépenser de points, une fois par personnage. Comme c'est de la stat gratuite, la plupart des joueurs finissent par parchoter leurs caracs principales jusqu'au plafond. C'est exactement pour ça que l'optimiseur prend un perso parchoté à fond comme point de départ par défaut.</p>

<h2>L'optimiseur te suppose parchoté à fond</h2>
<p>Un nouveau build démarre comme si tes caracs étaient parchotées au maximum. Si ce n'est pas le cas, l'outil optimise un perso un peu plus riche que celui que tu joues vraiment : tes totaux, les <a href="/guides/reading-an-item/">conditions d'items que tu remplis</a> et la meilleure répartition de tes points bougent tous. Ouvre la page caractéristiques de ton build et mets ton vrai niveau de parchotage pour chaque stat. Ça prend dix secondes, et toutes les propositions suivantes collent à ton vrai perso.</p>

<h2>Le piège des versions : chaque Dofus a ses propres règles</h2>
<p>Le parchotage est un des endroits où les [[versions:count]] versions diffèrent vraiment, donc une habitude prise sur l'une peut t'induire en erreur sur une autre sans que tu t'en rendes compte.</p>
<ul>
<li><strong>Dofus moderne (Dofus 3, la bêta et Dofus 2) et Dofus Touch :</strong> les points de parchotage sont comptés séparément des points que tu investis, donc tes parchemins ne rendent jamais tes points investis plus chers. Le Dofus moderne a adopté cette règle en octobre 2018 ; Touch applique la même.</li>
<li><strong>Dofus Retro (1.29) :</strong> l'ancienne règle tient toujours. Les parchemins comptent comme des points normaux sur la courbe de coût, donc un perso parchoté à 100 dans une carac paie déjà le palier cher pour son tout premier point investi. Là-bas, parchoter est un vrai choix stratégique, pas un cadeau.</li>
<li><strong>Le plafond de parchotage change aussi :</strong> 100 dans la plupart des versions, 101 en Retro, et jusqu'à 150 sur Touch depuis la mise à jour Dédale.</li>
</ul>
<p>Si tu ne sais pas quelles règles suit ta version, le <a href="/guides/versions-explained/">guide des versions</a> détaille ce qui fait de chacune un jeu à part.</p>

<h2>Si tu n'as pas encore parchoté</h2>
<p>Tu peux quand même t'organiser autour. Mets ton vrai parchotage, construis, et l'outil travaille avec le perso que tu as aujourd'hui plutôt qu'un perso idéalisé. Plus tard, quand tu parchotes plus, mets à jour le chiffre et retaille : tu vas souvent libérer des points investis et débloquer des items que tu ne pouvais pas porter. Parchoter d'abord ta carac de dégâts principale, c'est le conseil classique, mais pondère-le selon ton contenu, comme tu le ferais pour <a href="/guides/stats-explained/">n'importe quelle autre stat</a>.</p>

<p><em>Pas sûr d'où en est ton perso ? <a href="/setup/">Ouvre ton build</a>, mets tes parchemins et retaille pour voir ton vrai build.</em></p>
''',
            },
            'es': {
                'title': 'Pergaminos y características: ajusta bien tu base',
                'desc': "Los pergaminos suben tus características de base para siempre, y el optimizador te supone pergamineado al máximo. Cómo funciona en cada versión.",
                'lead': "Los pergaminos cambian en silencio cada número que te da la herramienta, y un build nuevo asume que ya los tienes todos. Ajustar tu pergamineo es cosa de dos minutos que hace que cada sugerencia encaje con tu personaje real.",
                'body': '''
<h2>Qué hace de verdad un pergamino</h2>
<p>Un pergamino sube de forma permanente una característica de base. Lees un pergamino de Fuerza y conservas esa Fuerza para siempre, sin gastar puntos, una vez por personaje. Como es una característica gratis, la mayoría de jugadores acaba pergamineando sus características principales hasta el tope. Por eso el optimizador toma un personaje pergamineado al máximo como punto de partida por defecto.</p>

<h2>El optimizador te supone pergamineado al máximo</h2>
<p>Un build nuevo empieza como si tus características estuvieran pergamineadas al máximo. Si las tuyas no lo están, la herramienta optimiza un personaje algo más rico que el que juegas de verdad: tus totales, las <a href="/guides/reading-an-item/">condiciones de objetos que cumples</a> y la mejor forma de repartir tus puntos se mueven. Abre la página de características de tu build y pon tu nivel real de pergamineo en cada característica. Tarda diez segundos, y todas las sugerencias siguientes encajan con tu personaje real.</p>

<h2>El truco de las versiones: cada Dofus juega con sus propias reglas</h2>
<p>El pergamineo es uno de los sitios donde las [[versions:count]] versiones difieren de verdad, así que una costumbre de una puede engañarte en otra sin que te des cuenta.</p>
<ul>
<li><strong>Dofus moderno (Dofus 3, la beta y Dofus 2) y Dofus Touch:</strong> los puntos de pergamino se cuentan aparte de los que inviertes, así que tus pergaminos nunca encarecen tus puntos invertidos. El Dofus moderno adoptó esto en octubre de 2018; Touch usa la misma regla.</li>
<li><strong>Dofus Retro (1.29):</strong> sigue valiendo la regla antigua. Los pergaminos cuentan como puntos normales en la curva de coste, así que un personaje pergamineado a 100 en una característica ya paga el tramo caro en su primerísimo punto invertido. Ahí, pergaminear es una decisión estratégica real, no un regalo.</li>
<li><strong>El tope de pergamineo también cambia:</strong> 100 en la mayoría de versiones, 101 en Retro y hasta 150 en Touch desde la actualización Dédalo.</li>
</ul>
<p>Si no sabes qué reglas sigue tu versión, la <a href="/guides/versions-explained/">guía de versiones</a> explica qué hace de cada una un juego aparte.</p>

<h2>Si aún no has pergamineado</h2>
<p>Igual puedes planificar con ello en cuenta. Pon tu pergamineo real, construye, y la herramienta trabaja con el personaje que tienes hoy en vez de uno idealizado. Más adelante, cuando pergaminees más, actualiza el número y vuelve a optimizar: a menudo liberarás puntos invertidos y desbloquearás objetos que antes no podías llevar. Pergaminear primero tu característica de daño principal es el consejo habitual, pero pondéralo según el contenido que juegas, igual que <a href="/guides/stats-explained/">valorarías cualquier otra característica</a>.</p>

<p><em>¿No sabes cómo está tu personaje? <a href="/setup/">Abre tu build</a>, pon tus pergaminos y vuelve a optimizar para ver tu build real.</em></p>
''',
            },
            'pt': {
                'title': 'Pergaminhos e características: acerte seus atributos de base',
                'desc': "Pergaminhos sobem seus atributos de base para sempre, e o otimizador assume você totalmente pergaminhado. Como funciona por versão de Dofus e por que importa.",
                'lead': "Pergaminhos mudam em silêncio cada número que a ferramenta te dá, e um build novo assume que você já tem todos. Acertar seu pergaminho leva dois minutos e faz cada sugestão servir no seu personagem real.",
                'body': '''
<h2>O que um pergaminho faz de verdade</h2>
<p>Um pergaminho sobe permanentemente uma característica de base. Você lê um pergaminho de Força e mantém aquela Força para sempre, sem gastar pontos, uma vez por personagem. Como é atributo de graça, a maioria dos jogadores acaba pergaminhando suas características principais até o teto. É exatamente por isso que o otimizador toma um personagem totalmente pergaminhado como ponto de partida padrão.</p>

<h2>O otimizador assume você totalmente pergaminhado</h2>
<p>Um build novo começa como se suas características estivessem pergaminhadas ao máximo. Se as suas não estão, a ferramenta otimiza um personagem um pouco mais rico que o que você joga de fato: seus totais, as <a href="/guides/reading-an-item/">condições de itens que você cumpre</a> e a melhor forma de distribuir seus pontos mudam. Abra a página de características do seu build e coloque seu nível real de pergaminho em cada atributo. Leva dez segundos, e todas as sugestões seguintes vão servir no seu personagem real.</p>

<h2>A pegadinha das versões: cada Dofus joga com as próprias regras</h2>
<p>O pergaminho é um dos pontos em que as [[versions:count]] versões realmente diferem, então um hábito de uma pode te enganar em outra sem você perceber.</p>
<ul>
<li><strong>Dofus moderno (Dofus 3, o beta e Dofus 2) e Dofus Touch:</strong> os pontos de pergaminho são contados separadamente dos que você investe, então seus pergaminhos nunca encarecem seus pontos investidos. O Dofus moderno adotou isso em outubro de 2018; o Touch usa a mesma regra.</li>
<li><strong>Dofus Retro (1.29):</strong> a regra antiga ainda vale. Pergaminhos contam como pontos normais na curva de custo, então um personagem pergaminhado a 100 numa característica já paga a faixa cara no primeiríssimo ponto investido. Ali, pergaminhar é uma decisão estratégica de verdade, não um presente.</li>
<li><strong>O teto de pergaminho também muda:</strong> 100 na maioria das versões, 101 no Retro e até 150 no Touch desde a atualização Dédalo.</li>
</ul>
<p>Se você não sabe quais regras a sua versão segue, o <a href="/guides/versions-explained/">guia das versões</a> explica o que faz de cada uma um jogo à parte.</p>

<h2>Se você ainda não pergaminhou</h2>
<p>Dá para planejar com isso em mente mesmo assim. Coloque seu pergaminho real, monte, e a ferramenta trabalha com o personagem que você tem hoje em vez de um idealizado. Depois, quando pergaminhar mais, atualize o número e otimize de novo: você costuma liberar pontos investidos e desbloquear itens que não podia usar. Pergaminhar primeiro sua característica de dano principal é o conselho de sempre, mas pondere conforme o conteúdo que você joga, do mesmo jeito que <a href="/guides/stats-explained/">avaliaria qualquer outro atributo</a>.</p>

<p><em>Não sabe como está seu personagem? <a href="/setup/">Abra seu build</a>, coloque seus pergaminhos e otimize de novo para ver seu build real.</em></p>
''',
            },
            'de': {
                'title': 'Schriftrollen und Eigenschaften: deine Grundwerte richtig setzen',
                'desc': "Schriftrollen heben deine Grundwerte dauerhaft, und der Optimierer nimmt sie als voll genutzt an. Wie das je nach Dofus-Version funktioniert und warum es zählt.",
                'lead': "Schriftrollen verändern leise jede Zahl, die dir das Werkzeug gibt, und ein neuer Build nimmt an, dass du sie alle schon hast. Deinen Schriftrollen-Stand richtig zu setzen dauert zwei Minuten und lässt jeden Vorschlag zu deinem echten Charakter passen.",
                'body': '''
<h2>Was eine Schriftrolle wirklich macht</h2>
<p>Eine Schriftrolle hebt dauerhaft eine Grundeigenschaft. Du liest eine Stärke-Schriftrolle und behältst diese Stärke für immer, ohne Punkte auszugeben, einmal pro Charakter. Weil es Gratis-Wert ist, steigern die meisten Spieler ihre wichtigsten Eigenschaften irgendwann mit Schriftrollen bis zur Obergrenze. Genau deshalb nimmt der Optimierer einen mit Schriftrollen voll gesteigerten Charakter als Standard-Ausgangspunkt.</p>

<h2>Der Optimierer nimmt alle Schriftrollen als genutzt an</h2>
<p>Ein neuer Build startet, als wären deine Eigenschaften mit Schriftrollen auf dem Maximum. Wenn deine das nicht sind, optimiert das Werkzeug einen etwas reicheren Charakter als den, den du wirklich spielst: deine Summen, die <a href="/guides/reading-an-item/">Item-Bedingungen, die du erfüllst</a>, und die beste Punkteverteilung verschieben sich alle. Öffne die Eigenschaften-Seite deines Builds und trag deinen echten Schriftrollen-Stand für jeden Wert ein. Das dauert zehn Sekunden, und jeder Vorschlag danach passt zu deinem echten Charakter.</p>

<h2>Der Versions-Haken: jede Dofus-Version hat eigene Regeln</h2>
<p>Schriftrollen sind einer der Punkte, an denen sich die [[versions:count]] Versionen wirklich unterscheiden, also kann dich eine Gewohnheit aus der einen in der anderen leise in die Irre führen.</p>
<ul>
<li><strong>Modernes Dofus (Dofus 3, die Beta und Dofus 2) und Dofus Touch:</strong> Punkte aus Schriftrollen werden getrennt von deinen investierten Punkten gezählt, also machen deine Schriftrollen deine investierten Punkte nie teurer. Das moderne Dofus übernahm das im Oktober 2018; Touch nutzt dieselbe Regel.</li>
<li><strong>Dofus Retro (1.29):</strong> die alte Regel gilt weiter. Schriftrollen zählen als normale Punkte auf der Kostenkurve, also zahlt ein Charakter mit 100 aus Schriftrollen in einer Eigenschaft schon für seinen allerersten investierten Punkt die teure Stufe. Dort sind Schriftrollen eine echte strategische Entscheidung, kein Geschenk.</li>
<li><strong>Auch die Obergrenze unterscheidet sich:</strong> 100 in den meisten Versionen, 101 in Retro und bis zu 150 auf Touch seit dem Dädalus-Update.</li>
</ul>
<p>Wenn du nicht sicher bist, welchen Regeln deine Version folgt, erklärt der <a href="/guides/versions-explained/">Versionen-Guide</a>, was jede zu einem eigenen Spiel macht.</p>

<h2>Wenn du noch keine Schriftrollen genutzt hast</h2>
<p>Du kannst trotzdem darum herum planen. Trag deinen echten Schriftrollen-Stand ein, bau, und das Werkzeug arbeitet mit dem Charakter, den du heute hast, statt mit einem idealisierten. Später, wenn du mehr Schriftrollen liest, aktualisiere die Zahl und optimiere erneut: oft werden investierte Punkte frei und du schaltest Items frei, die du vorher nicht tragen konntest. Zuerst die Eigenschaft deines Schadenselements mit Schriftrollen zu steigern ist der übliche Rat, aber gewichte ihn nach dem Inhalt, den du spielst, genauso wie du <a href="/guides/stats-explained/">jeden anderen Wert bewerten</a> würdest.</p>

<p><em>Nicht sicher, wo dein Charakter steht? <a href="/setup/">Öffne deinen Build</a>, setz deine Schriftrollen und optimiere erneut, um deinen echten Build zu sehen.</em></p>
''',
            },
        },
    },
    # ------------------------------------------------------------------ #
    'resistance-explained': {
        'published': '2026-07-22',
        'i18n': {
            'en': {
                'title': 'How much resistance you actually need',
                'desc': "No, 100% resistance is not reachable in Dofus: percent resist caps at 50% (35% on Touch), so nothing makes you immune. Fixed vs percent, and when surplus helps.",
                'lead': "Resistance is the most misunderstood defensive stat in Dofus. More is not always better, and there is a hard ceiling that quietly wastes anything you stack past it.",
                'body': '''
<h2>Two kinds of resistance</h2>
<p>Dofus has two separate defensive stats with the same name. <strong>Fixed</strong> (linear) resistance subtracts a flat amount from every hit you take. <strong>Percent</strong> resistance reduces the damage by a percentage. They stack, and the fixed part is applied first, then the percentage. Fixed resistance shines against lots of small hits; percent shines against big ones. Most gear gives percent, which is where the confusion starts.</p>

<h2>The 50% ceiling (35% on Touch)</h2>
<p>Percent elemental resistance is <strong>hard-capped at 50%</strong> for players on Dofus 3, the beta, Dofus 2 and Dofus Retro (1.29). Dofus Touch is the exception: since update 1.59 (June 2023), its cap is <strong>35%</strong> per element, in PvM and PvP alike. Once an element sits at the cap, more percent resistance in that element does nothing against normal damage. So a set that reads +65% Fire resist is really only using 50 of it, or 35 on Touch. The optimizer knows this and will not waste your build chasing percent resist past the useful ceiling, which is why it sometimes stops adding resist gear that looks like it should help. This is also the answer to the question players ask most often about resistance: <strong>100% is not reachable</strong>, and no amount of percent resist ever makes you immune to an element.</p>

<h2>When surplus still helps</h2>
<p>There is one situation where stacking past the cap pays off: <strong>vulnerability</strong>. In PvP, and with some monster mechanics, your resistances get lowered by debuffs. A buffer above the cap keeps you there even after a -10% vulnerability, so competitive PvP players deliberately overstack one or two elements. Fixed resistance, by contrast, has no cap at all, so every point of it is always doing something, especially against chip damage and multi-hit spells.</p>

<h2>How to weight it in the tool</h2>
<p>For PvM, put weight on percent resist for the elements that actually threaten you and stop worrying once the build reaches the cap. For PvP, push it higher on purpose for the vulnerability buffer, and give fixed resist some weight too. You do not enter target numbers item by item: you tell the tool how much resistance is worth to you in the <a href="/guides/tuning-your-weights/">weights</a>, the same way you would <a href="/guides/stats-explained/">value any other stat</a>, and it finds the set that fits.</p>

<p><em>Not sure your defence is pulling its weight? <a href="/quickstart/">Build a set</a>, crank the resist weights and see what the optimizer keeps.</em></p>
''',
            },
            'fr': {
                'title': 'De combien de résistance tu as vraiment besoin',
                'desc': "Non, les 100 % de résistance sont impossibles sur Dofus : on plafonne à 50 % (35 % sur Touch), rien ne rend immunisé. Fixe vs pourcentage, et le surplus.",
                'lead': "La résistance est la stat défensive la plus mal comprise de Dofus. Plus n'est pas toujours mieux, et il y a un plafond dur qui gaspille en silence tout ce que tu empiles au-delà.",
                'body': '''
<h2>Deux types de résistance</h2>
<p>Dofus a deux stats défensives distinctes qui portent le même nom. La résistance <strong>fixe</strong> (linéaire) retire un montant fixe à chaque coup que tu prends. La résistance en <strong>pourcentage</strong> réduit les dégâts d'un certain pourcentage. Elles se cumulent, et la partie fixe s'applique d'abord, le pourcentage ensuite. La fixe brille contre plein de petits coups ; le pourcentage brille contre les gros. La plupart du stuff donne du pourcentage, et c'est là que naît la confusion.</p>

<h2>Le plafond de 50 % (35 % sur Touch)</h2>
<p>La résistance élémentaire en pourcentage est <strong>plafonnée à 50 %</strong> pour les joueurs sur Dofus 3, la bêta, Dofus 2 et Dofus Retro (1.29). Dofus Touch fait exception : depuis la mise à jour 1.59 (juin 2023), le plafond y est de <strong>35 %</strong> par élément, en PvM comme en PvP. Une fois un élément au plafond, ajouter du pourcentage dans cet élément ne fait plus rien contre les dégâts normaux. Donc un stuff affiché +65 % de résistance Feu n'en utilise réellement que 50, ou 35 sur Touch. L'optimiseur le sait et ne gaspille pas ton build à courir après du pourcentage au-delà du plafond utile : c'est pour ça qu'il arrête parfois de mettre des items resist qui semblent utiles. C'est aussi la réponse à la question qu'on pose le plus souvent sur la résistance : <strong>les 100 % sont hors d'atteinte</strong>, et aucun pourcentage ne rend immunisé à un élément.</p>

<h2>Quand le surplus sert encore</h2>
<p>Il y a une situation où dépasser le plafond vaut le coup : la <strong>vulnérabilité</strong>. En PvP, et avec certaines mécaniques de monstres, tes résistances sont baissées par des debuffs. Un buffer au-dessus du plafond t'y maintient même après une vulnérabilité de -10 %, donc les joueurs de PvP compétitif sur-empilent volontairement un ou deux éléments. La résistance fixe, elle, n'a aucun plafond : chaque point sert toujours à quelque chose, surtout contre les dégâts qui grignotent et les sorts multi-coups.</p>

<h2>Comment la pondérer dans l'outil</h2>
<p>En PvM, mets du poids sur le pourcentage de résistance des éléments qui te menacent vraiment et arrête de t'en soucier une fois le plafond atteint. En PvP, pousse-le plus haut exprès pour le buffer de vulnérabilité, et donne aussi du poids à la résistance fixe. Tu n'entres pas des cibles item par item : tu dis à l'outil combien la résistance vaut pour toi dans les <a href="/guides/tuning-your-weights/">poids</a>, comme tu le ferais pour <a href="/guides/stats-explained/">n'importe quelle autre stat</a>, et il trouve le stuff qui colle.</p>

<p><em>Pas sûr que ta défense soit rentable ? <a href="/quickstart/">Fais un stuff</a>, monte les poids de résistance et regarde ce que l'optimiseur garde.</em></p>
''',
            },
            'es': {
                'title': 'Cuánta resistencia necesitas de verdad',
                'desc': "No, el 100 % de resistencia no existe en Dofus: el tope es del 50 % (35 % en Touch), nada te hace inmune. Fija vs porcentaje y cuándo sirve el excedente.",
                'lead': "La resistencia es la característica defensiva peor entendida de Dofus. Más no siempre es mejor, y hay un techo duro que desperdicia en silencio todo lo que apiles por encima.",
                'body': '''
<h2>Dos tipos de resistencia</h2>
<p>Dofus tiene dos características defensivas distintas con el mismo nombre. La resistencia <strong>fija</strong> (lineal) resta una cantidad fija a cada golpe que recibes. La resistencia en <strong>porcentaje</strong> reduce el daño en un porcentaje. Se acumulan, y la parte fija se aplica primero y el porcentaje después. La fija brilla contra muchos golpes pequeños; el porcentaje brilla contra los grandes. La mayoría del equipo da porcentaje, y ahí empieza la confusión.</p>

<h2>El techo del 50 % (35 % en Touch)</h2>
<p>La resistencia elemental en porcentaje tiene un <strong>tope del 50 %</strong> para los jugadores en Dofus 3, la beta, Dofus 2 y Dofus Retro (1.29). Dofus Touch es la excepción: desde la actualización 1.59 (junio de 2023), su tope es del <strong>35 %</strong> por elemento, tanto en PvM como en PvP. Una vez que un elemento llega al tope, más porcentaje en ese elemento no hace nada contra el daño normal. Así que un equipo que pone +65 % de resistencia de Fuego solo usa 50 de verdad, o 35 en Touch. El optimizador lo sabe y no desperdicia tu build persiguiendo porcentaje por encima del techo útil: por eso a veces deja de añadir equipo de resistencia que parece que debería ayudar. Es también la respuesta a la pregunta más frecuente sobre la resistencia: <strong>el 100 % es inalcanzable</strong>, y ningún porcentaje te hace inmune a un elemento.</p>

<h2>Cuándo el excedente sí ayuda</h2>
<p>Hay una situación en la que pasar del tope compensa: la <strong>vulnerabilidad</strong>. En PvP, y con algunas mecánicas de monstruos, tus resistencias bajan por debuffs. Un margen por encima del tope te mantiene ahí incluso tras una vulnerabilidad de -10 %, así que en el PvP competitivo se sobreacumulan a propósito uno o dos elementos. La resistencia fija, en cambio, no tiene tope: cada punto siempre hace algo, sobre todo contra el daño que desgasta y los hechizos de varios golpes.</p>

<h2>Cómo ponderarla en la herramienta</h2>
<p>En PvM, da peso al porcentaje de resistencia de los elementos que de verdad te amenazan y deja de preocuparte una vez alcanzado el tope. En PvP, súbelo a propósito por el margen de vulnerabilidad, y da algo de peso también a la resistencia fija. No metes objetivos objeto a objeto: le dices a la herramienta cuánto vale la resistencia para ti en los <a href="/guides/tuning-your-weights/">pesos</a>, igual que <a href="/guides/stats-explained/">valorarías cualquier otra característica</a>, y ella encuentra el set que encaja.</p>

<p><em>¿No sabes si tu defensa rinde? <a href="/quickstart/">Monta un set</a>, sube los pesos de resistencia y mira qué conserva el optimizador.</em></p>
''',
            },
            'pt': {
                'title': 'Quanta resistência você realmente precisa',
                'desc': "Não, 100% de resistência não dá em Dofus: a porcentagem tem teto de 50% (35% no Touch), nada te deixa imune. Fixa vs porcentagem e quando o excedente ajuda.",
                'lead': "A resistência é o atributo defensivo mais mal compreendido de Dofus. Mais nem sempre é melhor, e existe um teto rígido que desperdiça em silêncio tudo o que você empilha além dele.",
                'body': '''
<h2>Dois tipos de resistência</h2>
<p>Dofus tem dois atributos defensivos distintos com o mesmo nome. A resistência <strong>fixa</strong> (linear) subtrai um valor fixo de cada golpe que você recebe. A resistência em <strong>porcentagem</strong> reduz o dano por uma porcentagem. Elas se somam, e a parte fixa é aplicada primeiro, a porcentagem depois. A fixa brilha contra muitos golpes pequenos; a porcentagem brilha contra os grandes. A maioria do equipamento dá porcentagem, e é aí que começa a confusão.</p>

<h2>O teto de 50% (35% no Touch)</h2>
<p>A resistência elemental em porcentagem tem <strong>teto de 50%</strong> para os jogadores no Dofus 3, no beta, no Dofus 2 e no Dofus Retro (1.29). O Dofus Touch é a exceção: desde a atualização 1.59 (junho de 2023), o teto lá é de <strong>35%</strong> por elemento, tanto no PvM quanto no PvP. Quando um elemento chega ao teto, mais porcentagem nesse elemento não faz nada contra o dano normal. Então um equipamento que mostra +65% de resistência de Fogo só usa 50 de verdade, ou 35 no Touch. O otimizador sabe disso e não desperdiça seu build atrás de porcentagem além do teto útil: é por isso que às vezes ele para de adicionar equipamento de resistência que parece que deveria ajudar. Essa também é a resposta à pergunta mais comum sobre resistência: <strong>100% é inalcançável</strong>, e nenhuma porcentagem deixa você imune a um elemento.</p>

<h2>Quando o excedente ainda ajuda</h2>
<p>Há uma situação em que passar do teto compensa: a <strong>vulnerabilidade</strong>. No PvP, e com algumas mecânicas de monstros, suas resistências são reduzidas por debuffs. Uma margem acima do teto te mantém nele mesmo depois de uma vulnerabilidade de -10%, então no PvP competitivo os jogadores sobrecarregam de propósito um ou dois elementos. A resistência fixa, por outro lado, não tem teto: cada ponto sempre faz algo, principalmente contra golpes leves e feitiços de vários golpes.</p>

<h2>Como ponderar na ferramenta</h2>
<p>No PvM, dê peso à porcentagem de resistência dos elementos que de fato te ameaçam e pare de se preocupar quando o build atinge o teto. No PvP, aumente de propósito pela margem de vulnerabilidade, e dê algum peso também à resistência fixa. Você não insere alvos item a item: você diz à ferramenta quanto a resistência vale para você nos <a href="/guides/tuning-your-weights/">pesos</a>, do mesmo jeito que <a href="/guides/stats-explained/">avaliaria qualquer outro atributo</a>, e ela encontra o set que encaixa.</p>

<p><em>Não sabe se sua defesa está valendo a pena? <a href="/quickstart/">Monte um set</a>, aumente os pesos de resistência e veja o que o otimizador mantém.</em></p>
''',
            },
            'de': {
                'title': 'Wie viel Resistenz du wirklich brauchst',
                'desc': "Nein, 100% Resistenz gibt es in Dofus nicht: Bei 50% ist Schluss (35% auf Touch), nichts macht immun. Fest vs Prozent und wann Überschuss hilft.",
                'lead': "Resistenz ist der am meisten missverstandene Verteidigungswert in Dofus. Mehr ist nicht immer besser, und es gibt eine harte Grenze, die alles darüber leise verschwendet.",
                'body': '''
<h2>Zwei Arten von Resistenz</h2>
<p>Dofus hat zwei getrennte Verteidigungswerte mit demselben Namen. <strong>Feste</strong> (lineare) Resistenz zieht von jedem Treffer einen festen Betrag ab. <strong>Prozentuale</strong> Resistenz senkt den Schaden um einen Prozentsatz. Sie stapeln sich, und der feste Teil wird zuerst angewendet, der Prozentsatz danach. Feste Resistenz glänzt gegen viele kleine Treffer; Prozent glänzt gegen große. Die meiste Ausrüstung gibt Prozent, und da fängt die Verwirrung an.</p>

<h2>Die 50%-Grenze (35% auf Touch)</h2>
<p>Prozentuale Elementarresistenz ist für Spieler in Dofus 3, der Beta, Dofus 2 und Dofus Retro (1.29) <strong>hart bei 50% gedeckelt</strong>. Dofus Touch ist die Ausnahme: Seit Update 1.59 (Juni 2023) liegt die Grenze dort bei <strong>35%</strong> pro Element, im PvM wie im PvP. Sobald ein Element an der Grenze liegt, bringt mehr Prozent in diesem Element gegen normalen Schaden nichts. Eine Ausrüstung mit +65% Feuerresistenz nutzt also wirklich nur 50 davon, auf Touch sogar nur 35. Der Optimierer weiß das und verschwendet deinen Build nicht damit, Prozent-Resistenz über die nützliche Grenze zu jagen, weshalb er manchmal aufhört, Resistenz-Ausrüstung hinzuzufügen, die zu helfen scheint. Das ist zugleich die Antwort auf die häufigste Frage zur Resistenz: <strong>100% sind nicht erreichbar</strong>, und keine Prozent-Resistenz macht je immun gegen ein Element.</p>

<h2>Wann Überschuss doch hilft</h2>
<p>Es gibt eine Situation, in der es sich lohnt, über die Grenze hinaus zu stapeln: <strong>Verwundbarkeit</strong>. Im PvP und bei manchen Monster-Mechaniken werden deine Resistenzen durch Debuffs gesenkt. Mit einem Puffer über der Grenze bleibst du selbst nach einer -10%-Verwundbarkeit noch am Maximum, deshalb stapeln kompetitive PvP-Spieler bewusst ein oder zwei Elemente über. Feste Resistenz dagegen hat gar keine Grenze, also tut jeder Punkt davon immer etwas, besonders gegen Dauerschaden und Mehrfachtreffer-Zauber.</p>

<h2>Wie du sie im Werkzeug gewichtest</h2>
<p>Für PvM leg Gewicht auf Prozent-Resistenz der Elemente, die dich wirklich bedrohen, und mach dir keine Sorgen mehr, sobald der Build die Grenze erreicht. Für PvP schieb sie bewusst höher für den Verwundbarkeits-Puffer, und gib auch fester Resistenz etwas Gewicht. Du gibst keine Zielwerte Item für Item ein: du sagst dem Werkzeug in den <a href="/guides/tuning-your-weights/">Gewichten</a>, wie viel dir Resistenz wert ist, genauso wie du <a href="/guides/stats-explained/">jeden anderen Wert bewerten</a> würdest, und es findet das passende Set.</p>

<p><em>Nicht sicher, ob deine Verteidigung sich lohnt? <a href="/quickstart/">Bau ein Set</a>, dreh die Resistenz-Gewichte hoch und schau, was der Optimierer behält.</em></p>
''',
            },
        },
    },

    # ------------------------------------------------------------------ #
    'monster-weaknesses': {
        'published': '2026-07-23',
        'i18n': {
            'en': {
                'title': "Monster weaknesses: hit the element that hurts",
                'desc': "Every monster resists some elements and takes extra from another. How to find a weakness in the bestiary and turn it into a harder-hitting build.",
                'lead': "Every monster resists some elements and folds to another. Here is how to find a weakness in the bestiary, and how to turn it into real damage.",
                'body': '''
<h2>Same spell, very different damage</h2>
<p>Monsters do not take damage equally. Each one carries its own resistances to earth, fire, air and water (and neutral), so the same attack can lose half its punch against the wrong target and land full force against the right one. Before blaming your gear or your spells, check what you were hitting: picking targets by element is the cheapest damage boost in the game, in every version of Dofus.</p>

<h2>Reading a monster's card</h2>
<p>Open a monster in the <a href="/encyclopedia/monsters/">bestiary</a>: its card lists resistances element by element, and when one element clearly hurts it more than the rest, that weakness is highlighted. You can also filter the whole bestiary by weakness, which answers the practical question: which monsters should my earth build farm? Keep in mind that the same monster often resists more in its stronger versions, so a family that melts at low level can shrug off that element later on. (Not every card names one. When a monster's grades disagree about which element is weakest, the page marks each grade and leaves the summary blank rather than guess.)</p>
[[if-monsters:push-weak]]<p>On [[version]], a weakness is not always an element. Some monsters carry a negative <strong>Pushback Resistance</strong> on their card, and that value works like extra Pushback Damage on every push you land on them. Against those, a push into a wall or another fighter is worth more than usual, and the Pushback Damage in your build pays off.</p>
[[/if-monsters]]
<h2>Turning a weakness into a build</h2>
<p>If the monsters you farm share a weakness your class can hit, lean into it: weight that element and its characteristic (Strength for earth, Intelligence for fire, Agility for air, Chance for water) high in the optimizer and let it chase the gear that pushes that element. A <a href="/guides/mono-vs-multi-element/">focused build</a> multiplies what the weakness already gives you. That is how farming builds are born: not made for everything, made for the dungeon you run twenty times.</p>

<h2>When you cannot match the weakness</h2>
<p>You will not regear for every fight, and some classes are locked into their element. The good news: most of the win is simply avoiding the monster's strongest resistance. Hitting its second-best element is usually fine; feeding your damage into the element it was built to shrug off is what stings. In a team, hand the weak element to whoever already hits it, and remember the same logic in reverse: the elements monsters attack with decide which of <a href="/guides/resistance-explained/">your own resistances</a> matter.</p>

<p><em>Pick a dungeon you grind, look up its monsters in the <a href="/encyclopedia/monsters/">bestiary</a>, then <a href="/quickstart/">build a set</a> that leans into their weakness.</em></p>
''',
            },
            'fr': {
                'title': "Faiblesses des monstres : tape l'élément qui fait mal",
                'desc': "Chaque monstre résiste à certains éléments et prend très cher sur un autre. Comment repérer une faiblesse dans le bestiaire et en faire un build qui cogne.",
                'lead': "Chaque monstre résiste à certains éléments et plie face à un autre. Voilà comment repérer une faiblesse dans le bestiaire, et comment la transformer en vrais dégâts.",
                'body': '''
<h2>Même sort, dégâts très différents</h2>
<p>Les monstres n'encaissent pas tous pareil. Chacun a ses propres résistances en terre, feu, air et eau (et neutre), donc la même attaque peut perdre la moitié de sa force contre la mauvaise cible et taper plein pot contre la bonne. Avant d'accuser ton stuff ou tes sorts, regarde ce que tu frappais : choisir ses cibles par élément est le boost de dégâts le moins cher du jeu, dans toutes les versions de Dofus.</p>

<h2>Lire la fiche d'un monstre</h2>
<p>Ouvre un monstre dans le <a href="/encyclopedia/monsters/">bestiaire</a> : sa fiche liste les résistances élément par élément, et quand un élément lui fait clairement plus mal que les autres, cette faiblesse est mise en évidence. Tu peux aussi filtrer tout le bestiaire par faiblesse, ce qui répond à la vraie question : quels monstres mon build terre devrait-il farmer ? Garde en tête qu'un même monstre résiste souvent plus dans ses versions plus fortes : une famille qui fond à bas niveau peut encaisser cet élément plus tard. (Toutes les fiches n'en nomment pas une. Quand les grades d'un monstre ne s'accordent pas sur l'élément le plus faible, la page marque chaque grade et laisse le résumé vide plutôt que de deviner.)</p>
[[if-monsters:push-weak]]<p>Sur [[version]], une faiblesse n'est pas toujours un élément. Certains monstres affichent une <strong>Résistance Poussée</strong> négative sur leur fiche, et cette valeur agit comme des Dommages Poussée en plus sur chaque poussée que tu leur infliges. Contre eux, une poussée dans un mur ou dans un autre combattant vaut plus que d'habitude, et les Dommages Poussée de ton build rapportent.</p>
[[/if-monsters]]
<h2>Transformer une faiblesse en build</h2>
<p>Si les monstres que tu farmes partagent une faiblesse que ta classe peut exploiter, fonce : mets un gros poids sur cet élément et sa caractéristique (Force pour la terre, Intelligence pour le feu, Agilité pour l'air, Chance pour l'eau) dans l'optimiseur et laisse-le chercher le stuff qui booste cet élément. Un <a href="/guides/mono-vs-multi-element/">build mono-élément</a> multiplie ce que la faiblesse te donne déjà. C'est comme ça que naissent les builds de farm : pas faits pour tout, faits pour le donjon que tu refais vingt fois.</p>

<h2>Quand tu ne peux pas viser la faiblesse</h2>
<p>Tu ne vas pas te rééquiper pour chaque combat, et certaines classes sont bloquées sur leur élément. La bonne nouvelle : l'essentiel du gain, c'est simplement d'éviter la plus grosse résistance du monstre. Taper son deuxième meilleur élément passe en général très bien ; envoyer tes dégâts dans l'élément qu'il est fait pour encaisser, c'est ça qui pique. En équipe, laisse l'élément faible à celui qui le tape déjà, et pense à la logique inverse : les éléments avec lesquels les monstres attaquent déterminent lesquelles de <a href="/guides/resistance-explained/">tes résistances</a> comptent vraiment.</p>

<p><em>Choisis un donjon que tu enchaînes, regarde ses monstres dans le <a href="/encyclopedia/monsters/">bestiaire</a>, puis <a href="/quickstart/">fais un stuff</a> qui tape dans leur faiblesse.</em></p>
''',
            },
            'es': {
                'title': "Debilidades de los monstruos: pega en el elemento que duele",
                'desc': "Cada monstruo resiste unos elementos y sufre con otro. Cómo encontrar una debilidad en el bestiario y convertirla en un build que pega más fuerte.",
                'lead': "Cada monstruo resiste unos elementos y se derrite con otro. Aquí tienes cómo encontrar una debilidad en el bestiario y convertirla en daño de verdad.",
                'body': '''
<h2>Mismo hechizo, daño muy distinto</h2>
<p>Los monstruos no encajan el daño por igual. Cada uno tiene sus propias resistencias a tierra, fuego, aire y agua (y neutral), así que el mismo ataque puede perder la mitad de su fuerza contra el objetivo equivocado y entrar a tope contra el correcto. Antes de culpar a tu equipo o a tus hechizos, mira a qué le estabas pegando: elegir objetivos por elemento es la mejora de daño más barata del juego, en todas las versiones de Dofus.</p>

<h2>Leer la ficha de un monstruo</h2>
<p>Abre un monstruo en el <a href="/encyclopedia/monsters/">bestiario</a>: su ficha muestra las resistencias elemento a elemento, y cuando uno le duele claramente más que el resto, esa debilidad aparece resaltada. También puedes filtrar todo el bestiario por debilidad, lo que responde a la pregunta práctica: ¿qué monstruos debería farmear mi build de tierra? Ten en cuenta que un mismo monstruo a menudo resiste más en sus versiones más fuertes: una familia que se derrite a bajo nivel puede aguantar ese mismo elemento más adelante. (No todas las fichas nombran uno. Cuando los grados de un monstruo no coinciden en cuál es el elemento más débil, la página marca cada grado y deja el resumen vacío en lugar de adivinar.)</p>
[[if-monsters:push-weak]]<p>En [[version]], una debilidad no siempre es un elemento. Algunos monstruos muestran una <strong>Resistencia al empuje</strong> negativa en su ficha, y ese valor funciona como Daños de Empuje extra en cada empuje que les haces. Contra ellos, empujarlos contra una pared o contra otro luchador vale más de lo normal, y los Daños de Empuje de tu build rinden.</p>
[[/if-monsters]]
<h2>Convertir una debilidad en un build</h2>
<p>Si los monstruos que farmeas comparten una debilidad que tu clase puede explotar, apuesta por ella: dale un peso alto a ese elemento y a su característica (Fuerza para tierra, Inteligencia para fuego, Agilidad para aire, Suerte para agua) en el optimizador y deja que persiga el equipo que potencia ese elemento. Un <a href="/guides/mono-vs-multi-element/">build concentrado</a> multiplica lo que la debilidad ya te da. Así nacen los builds de farmeo: no hechos para todo, hechos para la mazmorra que repites veinte veces.</p>

<h2>Cuando no puedes apuntar a la debilidad</h2>
<p>No vas a reequiparte para cada combate, y algunas clases están ancladas a su elemento. La buena noticia: la mayor parte de la ganancia está en evitar la resistencia más alta del monstruo. Pegar en su segundo mejor elemento suele ir bien; meter tu daño en el elemento que está hecho para encajar es lo que sale caro. En equipo, déjale el elemento débil a quien ya lo pega, y recuerda la lógica inversa: los elementos con los que atacan los monstruos deciden cuáles de <a href="/guides/resistance-explained/">tus propias resistencias</a> importan.</p>

<p><em>Elige una mazmorra que repitas, busca sus monstruos en el <a href="/encyclopedia/monsters/">bestiario</a> y <a href="/quickstart/">monta un set</a> que explote su debilidad.</em></p>
''',
            },
            'pt': {
                'title': "Fraquezas dos monstros: bata no elemento que dói",
                'desc': "Cada monstro resiste a uns elementos e sofre com outro. Como achar uma fraqueza no bestiário e transformá-la num build que bate mais forte.",
                'lead': "Cada monstro resiste a uns elementos e derrete com outro. Veja como achar uma fraqueza no bestiário e como transformá-la em dano de verdade.",
                'body': '''
<h2>Mesmo feitiço, dano bem diferente</h2>
<p>Os monstros não tomam dano do mesmo jeito. Cada um tem suas próprias resistências a terra, fogo, ar e água (e neutro), então o mesmo ataque pode perder metade da força contra o alvo errado e entrar inteiro contra o certo. Antes de culpar seu equipamento ou seus feitiços, olhe no que você estava batendo: escolher alvos por elemento é o aumento de dano mais barato do jogo, em todas as versões de Dofus.</p>

<h2>Ler a ficha de um monstro</h2>
<p>Abra um monstro no <a href="/encyclopedia/monsters/">bestiário</a>: a ficha lista as resistências elemento por elemento, e quando um deles machuca claramente mais que os outros, essa fraqueza aparece destacada. Você também pode filtrar o bestiário inteiro por fraqueza, o que responde à pergunta prática: quais monstros meu build de terra deveria farmar? Lembre que um mesmo monstro muitas vezes resiste mais nas versões mais fortes: uma família que derrete em nível baixo pode aguentar esse mesmo elemento mais adiante. (Nem toda ficha nomeia um. Quando os graus de um monstro discordam sobre qual é o elemento mais fraco, a página marca cada grau e deixa o resumo vazio em vez de adivinhar.)</p>
[[if-monsters:push-weak]]<p>No [[version]], uma fraqueza nem sempre é um elemento. Alguns monstros mostram uma <strong>Resistência a empurrão</strong> negativa na ficha, e esse valor funciona como Danos de Empurrão extras em cada empurrão que você aplica neles. Contra eles, empurrar contra uma parede ou contra outro lutador vale mais do que o normal, e os Danos de Empurrão do seu build compensam.</p>
[[/if-monsters]]
<h2>Transformar uma fraqueza em build</h2>
<p>Se os monstros que você farma têm uma fraqueza em comum que sua classe consegue atingir, aposte nela: dê peso alto a esse elemento e à característica dele (Força para terra, Inteligência para fogo, Agilidade para ar, Sorte para água) no otimizador e deixe ele caçar o equipamento que impulsiona esse elemento. Um <a href="/guides/mono-vs-multi-element/">build concentrado</a> multiplica o que a fraqueza já te dá. É assim que nascem os builds de farm: não feitos para tudo, feitos para a masmorra que você repete vinte vezes.</p>

<h2>Quando não dá para mirar na fraqueza</h2>
<p>Você não vai se reequipar para cada luta, e algumas classes ficam presas ao próprio elemento. A boa notícia: a maior parte do ganho está em evitar a resistência mais alta do monstro. Bater no segundo melhor elemento costuma servir; jogar seu dano no elemento que ele foi feito para aguentar é o que custa caro. Em grupo, deixe o elemento fraco com quem já bate nele, e lembre da lógica inversa: os elementos com que os monstros atacam decidem quais das <a href="/guides/resistance-explained/">suas próprias resistências</a> importam.</p>

<p><em>Escolha uma masmorra que você repete, veja os monstros dela no <a href="/encyclopedia/monsters/">bestiário</a> e <a href="/quickstart/">monte um set</a> que explore a fraqueza deles.</em></p>
''',
            },
            'de': {
                'title': "Monster-Schwächen: hau auf das Element, das wehtut",
                'desc': "Jedes Monster steckt manche Elemente weg und leidet unter anderen. Wie du im Bestiarium Schwächen findest und daraus einen Build machst, der härter trifft.",
                'lead': "Jedes Monster steckt manche Elemente weg und knickt bei einem anderen ein. Hier siehst du, wie du im Bestiarium Schwächen findest und daraus echten Schaden machst.",
                'body': '''
<h2>Gleicher Zauber, ganz anderer Schaden</h2>
<p>Monster stecken Schaden nicht gleich weg. Jedes hat eigene Resistenzen gegen Erde, Feuer, Luft und Wasser (und Neutral), also kann derselbe Angriff gegen das falsche Ziel die halbe Wucht verlieren und beim richtigen voll einschlagen. Bevor du deiner Ausrüstung oder deinen Zaubern die Schuld gibst, schau, worauf du da gehauen hast: Ziele nach Element zu wählen ist der billigste Schadensboost im Spiel, in jeder Version von Dofus.</p>

<h2>Den Steckbrief eines Monsters lesen</h2>
<p>Öffne ein Monster im <a href="/encyclopedia/monsters/">Bestiarium</a>: sein Steckbrief listet die Resistenzen Element für Element, und wenn ihm ein Element deutlich mehr wehtut als der Rest, ist diese Schwäche hervorgehoben. Du kannst das ganze Bestiarium auch nach Schwäche filtern, was die praktische Frage beantwortet: welche Monster sollte mein Erd-Build farmen? Denk daran, dass dasselbe Monster in seinen stärkeren Varianten oft mehr aushält: eine Familie, die auf niedriger Stufe schmilzt, kann dasselbe Element später wegstecken. (Nicht jede Karte nennt eines. Wenn sich die Stufen eines Monsters uneinig sind, welches Element am schwächsten ist, markiert die Seite jede Stufe einzeln und lässt die Zusammenfassung leer, statt zu raten.)</p>
[[if-monsters:push-weak]]<p>In [[version]] ist eine Schwäche nicht immer ein Element. Manche Monster zeigen in ihrem Steckbrief eine negative <strong>Schubsresistenz</strong>, und dieser Wert wirkt wie zusätzlicher Schubsschaden bei jedem Schubs, den du ihnen verpasst. Gegen sie bringt ein Schubs gegen eine Wand oder einen anderen Kämpfer mehr als sonst, und der Schubsschaden in deinem Build zahlt sich aus.</p>
[[/if-monsters]]
<h2>Aus einer Schwäche einen Build machen</h2>
<p>Wenn die Monster, die du farmst, eine Schwäche teilen, die deine Klasse treffen kann, zieh es durch: gewichte dieses Element und seinen Wert (Stärke für Erde, Intelligenz für Feuer, Flinkheit für Luft, Glück für Wasser) im Optimierer hoch und lass ihn die Ausrüstung suchen, die das Element pusht. Ein <a href="/guides/mono-vs-multi-element/">fokussierter Build</a> multipliziert, was die Schwäche dir schon schenkt. So entstehen Farm-Builds: nicht für alles gemacht, sondern für den Dungeon, den du zwanzigmal läufst.</p>

<h2>Wenn du die Schwäche nicht treffen kannst</h2>
<p>Du rüstest nicht für jeden Kampf um, und manche Klassen sind auf ihr Element festgelegt. Die gute Nachricht: der größte Gewinn liegt schon darin, die stärkste Resistenz des Monsters zu meiden. Das Element mit seiner zweitniedrigsten Resistenz zu wählen, reicht meist aus; deinen Schaden in das Element zu stecken, das es wegstecken soll, das kostet. Im Team überlass das schwache Element dem, der es ohnehin trifft, und denk an die umgekehrte Logik: die Elemente, mit denen Monster angreifen, entscheiden, welche <a href="/guides/resistance-explained/">deiner eigenen Resistenzen</a> zählen.</p>

<p><em>Such dir einen Dungeon, den du ständig läufst, schau seine Monster im <a href="/encyclopedia/monsters/">Bestiarium</a> nach und <a href="/quickstart/">bau ein Set</a>, das ihre Schwäche voll ausnutzt.</em></p>
''',
            },
        },
    },

    # ------------------------------------------------------------------ #
    # Retro dofus slots take only Dofus, no trophies or prysmaradites
    'dofus-and-trophies': {
        'published': '2026-08-11',
        'i18n': {
            'en': {
                'title': 'Dofus and trophies: how to fill your six slots',
                'desc': "Six slots, and up to three families competing for them: trophies, Dofus and Prysmaradites. What goes where, and what it costs you.",
                'lead': "Every character has six of these slots, and in the modern game they are the most crowded decision in your build. Here is what can go in them and how to choose.",
                'body': '''
<h2>Six slots, three families</h2>
<p>Your character carries <strong>six</strong> of these slots, in every version of the game. What you can put in them is where the versions part ways. In Dofus 3, the beta and Dofus 2 there are over three hundred candidates, and they come in three families: <strong>trophies</strong>, <strong>Dofus</strong> proper, and <strong>Prysmaradites</strong>. Dofus Touch has the trophies and the Dofus, from its own roster, and no Prysmaradites.</p>

<h2>Trophies: some free, some with a price</h2>
<p>On [[slot-version]], trophies arrive in tiers, and many of them cost nothing: a [[name:12712]] (level [[level:12712]]) gives [[lines:12712]] and an [[name:12713]] (level [[level:12713]]) gives [[lines:12713]], with nothing taken back. Others make you pay from the very first tier, and this is where players get caught: a [[name:13748]] gives <strong>[[lines:13748]]</strong>, and a [[name:13829]] gives <strong>[[lines:13829]]</strong>. The higher the tier, the more such a trophy asks back.[[if:34612]] Summoners have one of their own: a [[name:34612]] (level [[level:34612]]) gives [[lines:34612]].[[/if]][[if:34613]] A [[name:34613]] (level [[level:34613]]) gives [[lines:34613]].[[/if]][[if:34616]] A [[name:34616]] (level [[level:34616]]) gives [[lines:34616]], a trophy for carrying and farming rather than for damage.[[/if]][[trophy-condition]]</p>

<h2>Dofus[[if:22018]] and Prysmaradites[[/if]]: the expensive end</h2>
<p>On [[slot-version]], the Dofus themselves are broad rather than sharp:</p>
<ul>
[[if:7115]]<li>an [[name:7115]] gives [[lines:7115]];</li>
[[/if]]<li>an [[name:7043]] gives [[lines:7043]].</li>
</ul>
<p>They are the quest reward at the end of very long chains, and they are worth a slot for exactly that breadth.[[if:22018:lines]] Prysmaradites go back to trading: a [[name:22018]], at level [[level:22018]], gives <strong>[[lines:22018]]</strong>. That loss is not a rounding error, so a Prysmaradite has to earn its slot against a Dofus that costs you nothing.[[/if]][[if:22018:nolines]] On [[slot-version]], Prysmaradites carry no characteristic line: each one gives an effect during the fight instead, [[name:22018]] (level [[level:22018]]) among them. The optimizer counts characteristics, so those effects stay out of its sums, and whether one is worth a slot is your call.[[/if]]</p>

<h2>Dofus Retro plays a much simpler game</h2>
<p>Retro has <strong>no trophies and no Prysmaradites at all</strong>. Its six slots are filled from seventeen items, and twelve of those are the classic level 6 Dofus: Emerald, Turquoise, Crimson, Vulbis, Ochre, Ivory, Cawwot, Ebony, Kaliptus and the rest. There is no tier ladder and no trade-off family to weigh. If you learned the modern trophy game, none of that thinking transfers to Retro, and the reverse is just as true.</p>

<h2>Let the optimizer weigh the trade</h2>
<p>This is a slot where counting by hand goes wrong fast, because the drawbacks are in different currencies from the gains: is an AP worth the MP it costs? Is lock worth the dodge it takes? The optimizer already knows every candidate and every penalty attached to it, and it weighs them against your own priorities rather than against a tier list. Set what you care about, run it, and read what it put in those six slots.</p>

<p><em>Curious what the six slots should hold for your character? <a href="/setup/">Build it here.</a></em></p>
''',
            },
            'fr': {
                'title': 'Dofus et trophées : comment remplir tes six emplacements',
                'desc': "Six emplacements, et jusqu'à trois familles qui se les disputent : trophées, Dofus et Prysmaradites. Ce qui va où, et ce que ça te coûte.",
                'lead': "Chaque personnage a six de ces emplacements, et sur le jeu moderne c'est la décision la plus disputée de ton build. Voilà ce qui peut y aller et comment choisir.",
                'body': '''
<h2>Six emplacements, trois familles</h2>
<p>Ton personnage porte <strong>six</strong> de ces emplacements, dans toutes les versions du jeu. Ce que tu peux y mettre, en revanche, sépare les versions. Sur Dofus 3, la beta et Dofus 2, plus de trois cents candidats se présentent, répartis en trois familles : les <strong>trophées</strong>, les <strong>Dofus</strong> eux-mêmes, et les <strong>Prysmaradites</strong>. Dofus Touch a les trophées et les Dofus, avec son propre catalogue, et pas de Prysmaradites.</p>

<h2>Les trophées : certains gratuits, d'autres avec une facture</h2>
<p>Sur [[slot-version]], les trophées arrivent par paliers, et beaucoup ne coûtent rien : un [[name:12712]] (niveau [[level:12712]]) donne [[lines:12712]] et un [[name:12713]] (niveau [[level:12713]]) donne [[lines:12713]], sans rien reprendre. D'autres font payer dès le premier palier, et c'est là que les joueurs se font avoir : un [[name:13748]] donne <strong>[[lines:13748]]</strong>, et un [[name:13829]] donne <strong>[[lines:13829]]</strong>. Plus le palier est haut, plus ce genre de trophée réclame en échange.[[if:34612]] Les invocateurs ont le leur : un [[name:34612]] (niveau [[level:34612]]) donne [[lines:34612]].[[/if]][[if:34613]] Un [[name:34613]] (niveau [[level:34613]]) donne [[lines:34613]].[[/if]][[if:34616]] Une [[name:34616]] (niveau [[level:34616]]) donne [[lines:34616]], un trophée pour porter et farmer plutôt que pour taper.[[/if]][[trophy-condition]]</p>

<h2>Dofus[[if:22018]] et Prysmaradites[[/if]] : le haut du panier</h2>
<p>Sur [[slot-version]], les Dofus eux-mêmes sont larges plutôt que pointus :</p>
<ul>
[[if:7115]]<li>un [[name:7115]] donne [[lines:7115]] ;</li>
[[/if]]<li>un [[name:7043]] donne [[lines:7043]].</li>
</ul>
<p>Ce sont les récompenses de très longues quêtes, et c'est exactement cette largeur qui justifie un emplacement.[[if:22018:lines]] Les Prysmaradites, elles, donnent un bonus en échange d'un malus : un [[name:22018]], niveau [[level:22018]], donne <strong>[[lines:22018]]</strong>. Cette perte n'est pas un détail, donc une Prysmaradite doit mériter sa place face à un Dofus qui, lui, ne coûte rien.[[/if]][[if:22018:nolines]] Sur [[slot-version]], les Prysmaradites ne portent aucune ligne de caractéristique : chacune donne plutôt un effet pendant le combat, [[name:22018]] (niveau [[level:22018]]) par exemple. L'optimiseur compte les caractéristiques, donc ces effets restent hors de ses calculs, et c'est à toi de juger si l'une d'elles vaut un emplacement.[[/if]]</p>

<h2>Dofus Retro joue à un jeu bien plus simple</h2>
<p>Retro n'a <strong>ni trophées ni Prysmaradites</strong>. Ses six emplacements se remplissent parmi dix-sept objets, dont douze sont les Dofus classiques de niveau 6 : Émeraude, Turquoise, Pourpre, Vulbis, Ocre, Ivoire, Cawotte, Ébène, Kaliptus et les autres. Pas d'échelle de paliers, pas de famille à contrepartie à peser. Si tu as appris le jeu des trophées sur le moderne, rien de ce raisonnement ne se transpose sur Retro, et l'inverse est tout aussi vrai.</p>

<h2>Laisse l'optimiseur peser l'échange</h2>
<p>C'est un emplacement où le calcul à la main dérape vite, parce que les contreparties ne sont pas dans la même monnaie que les gains : est-ce qu'un PA vaut le PM qu'il coûte ? Est-ce que du tacle vaut la fuite qu'il te prend ? L'optimiseur connaît déjà chaque candidat et chaque malus qui y est attaché, et il les pèse selon tes propres priorités plutôt que selon une tier list. Règle ce qui compte pour toi, lance, et regarde ce qu'il a mis dans ces six emplacements.</p>

<p><em>Curieux de savoir ce que devraient porter tes six emplacements ? <a href="/setup/">Construis-le ici.</a></em></p>
''',
            },
            'es': {
                'title': 'Dofus y trofeos: cómo llenar tus seis ranuras',
                'desc': "Seis ranuras y hasta tres familias que se las disputan: trofeos, Dofus y Prysmaradites. Qué va en cada una y qué te cuesta.",
                'lead': "Todo personaje tiene seis de estas ranuras y, en el juego moderno, son la decisión más disputada de tu build. Esto es lo que puede ir en ellas y cómo elegir.",
                'body': '''
<h2>Seis ranuras, tres familias</h2>
<p>Tu personaje lleva <strong>seis</strong> de estas ranuras en todas las versiones del juego. Lo que puedes meter en ellas es donde las versiones se separan. En Dofus 3, la beta y Dofus 2 hay más de trescientos candidatos, repartidos en tres familias: <strong>trofeos</strong>, <strong>Dofus</strong> propiamente dichos y <strong>Prysmaradites</strong>. Dofus Touch tiene los trofeos y los Dofus, con su propio catálogo, y ningún Prysmaradite.</p>

<h2>Los trofeos: unos gratis, otros con factura</h2>
<p>En [[slot-version]], los trofeos llegan por escalones, y muchos no cuestan nada: un [[name:12712]] (nivel [[level:12712]]) da [[lines:12712]] y un [[name:12713]] (nivel [[level:12713]]) da [[lines:12713]], sin quitarte nada a cambio. Otros cobran desde el primer escalón, y ahí es donde pican los jugadores: un [[name:13748]] da <strong>[[lines:13748]]</strong>, y un [[name:13829]] da <strong>[[lines:13829]]</strong>. Cuanto más alto el escalón, más pide a cambio ese tipo de trofeo.[[if:34612]] Los invocadores tienen el suyo: un [[name:34612]] (nivel [[level:34612]]) da [[lines:34612]].[[/if]][[if:34613]] Un [[name:34613]] (nivel [[level:34613]]) da [[lines:34613]].[[/if]][[if:34616]] Una [[name:34616]] (nivel [[level:34616]]) da [[lines:34616]], un trofeo para cargar y farmear más que para pegar.[[/if]][[trophy-condition]]</p>

<h2>Dofus[[if:22018]] y Prysmaradites[[/if]]: la parte cara</h2>
<p>En [[slot-version]], los Dofus son amplios más que afilados:</p>
<ul>
[[if:7115]]<li>un [[name:7115]] da [[lines:7115]];</li>
[[/if]]<li>un [[name:7043]] da [[lines:7043]].</li>
</ul>
<p>Son la recompensa de cadenas de misiones larguísimas, y esa amplitud es justo lo que justifica una ranura.[[if:22018:lines]] Los Prysmaradites vuelven al trueque: un [[name:22018]], de nivel [[level:22018]], da <strong>[[lines:22018]]</strong>. Esa pérdida no es un detalle, así que un Prysmaradite tiene que ganarse la ranura frente a un Dofus que no te cuesta nada.[[/if]][[if:22018:nolines]] En [[slot-version]], los Prysmaradites no llevan ninguna línea de característica: cada uno da en cambio un efecto durante el combate, por ejemplo [[name:22018]] (nivel [[level:22018]]). El optimizador cuenta características, así que esos efectos quedan fuera de sus cuentas, y decidir si uno merece una ranura te toca a ti.[[/if]]</p>

<h2>Dofus Retro juega a algo mucho más sencillo</h2>
<p>Retro no tiene <strong>ni trofeos ni Prysmaradites</strong>. Sus seis ranuras se llenan con diecisiete objetos, y doce de ellos son los Dofus clásicos de nivel 6: Esmeralda, Turquesa, Púrpura, Vulbis, Ocre, Marfil, Zanahowia, Ébano, Kalipto y compañía. No hay escalera de niveles ni familia con contrapartida que sopesar. Si aprendiste el juego de los trofeos en el moderno, nada de ese razonamiento se traslada a Retro, y al revés igual.</p>

<h2>Deja que el optimizador pese el intercambio</h2>
<p>Es una ranura donde echar cuentas a mano se tuerce enseguida, porque las contrapartidas no están en la misma moneda que las ganancias: ¿vale un PA el PM que te cuesta? ¿Vale el placaje la huida que te quita? El optimizador ya conoce cada candidato y cada penalización que lleva pegada, y los pesa según tus prioridades y no según una tier list. Ajusta lo que te importa, ejecútalo y mira qué ha puesto en esas seis ranuras.</p>

<p><em>¿Con curiosidad por lo que deberían llevar tus seis ranuras? <a href="/setup/">Constrúyelo aquí.</a></em></p>
''',
            },
            'pt': {
                'title': 'Dofus e troféus: como preencher seus seis espaços',
                'desc': "Seis espaços e até três famílias disputando: troféus, Dofus e Prismaraditas. O que vai em cada um e quanto custa.",
                'lead': "Todo personagem tem seis desses espaços e, no jogo moderno, são a decisão mais disputada do seu build. Aqui está o que pode entrar neles e como escolher.",
                'body': '''
<h2>Seis espaços, três famílias</h2>
<p>Seu personagem carrega <strong>seis</strong> desses espaços, em todas as versões do jogo. O que dá para colocar neles é onde as versões se separam. No Dofus 3, no beta e no Dofus 2 há mais de trezentos candidatos, divididos em três famílias: <strong>troféus</strong>, <strong>Dofus</strong> propriamente ditos e <strong>Prismaraditas</strong>. O Dofus Touch tem os troféus e os Dofus, com o catálogo dele, e nenhuma Prismaradita.</p>

<h2>Troféus: uns de graça, outros com conta</h2>
<p>No [[slot-version]], os troféus vêm em degraus, e muitos não custam nada: um [[name:12712]] (nível [[level:12712]]) dá [[lines:12712]] e um [[name:12713]] (nível [[level:12713]]) dá [[lines:12713]], sem tirar nada de volta. Outros cobram desde o primeiro degrau, e é aí que os jogadores se dão mal: um [[name:13748]] dá <strong>[[lines:13748]]</strong>, e um [[name:13829]] dá <strong>[[lines:13829]]</strong>. Quanto mais alto o degrau, mais esse tipo de troféu cobra de volta.[[if:34612]] Os invocadores têm o deles: um [[name:34612]] (nível [[level:34612]]) dá [[lines:34612]].[[/if]][[if:34613]] Um [[name:34613]] (nível [[level:34613]]) dá [[lines:34613]].[[/if]][[if:34616]] Uma [[name:34616]] (nível [[level:34616]]) dá [[lines:34616]], um troféu para carregar e farmar mais do que para bater.[[/if]][[trophy-condition]]</p>

<h2>Dofus[[if:22018]] e Prismaraditas[[/if]]: a ponta cara</h2>
<p>No [[slot-version]], os Dofus são largos em vez de afiados:</p>
<ul>
[[if:7115]]<li>um [[name:7115]] dá [[lines:7115]];</li>
[[/if]]<li>um [[name:7043]] dá [[lines:7043]].</li>
</ul>
<p>São a recompensa de cadeias de missões longuíssimas, e é exatamente essa largura que justifica um espaço.[[if:22018:lines]] As Prismaraditas voltam à troca: uma [[name:22018]], de nível [[level:22018]], dá <strong>[[lines:22018]]</strong>. Essa perda não é detalhe, então uma Prismaradita precisa merecer o espaço diante de um Dofus que não custa nada.[[/if]][[if:22018:nolines]] No [[slot-version]], as Prismaraditas não têm nenhuma linha de característica: cada uma dá um efeito durante o combate, por exemplo [[name:22018]] (nível [[level:22018]]). O otimizador conta características, então esses efeitos ficam fora das contas dele, e decidir se uma merece um espaço é com você.[[/if]]</p>

<h2>O Dofus Retro joga um jogo bem mais simples</h2>
<p>O Retro não tem <strong>troféus nem Prismaraditas</strong>. Seus seis espaços são preenchidos entre dezessete itens, e doze deles são os Dofus clássicos de nível 6: Esmeralda, Turquesa, Carmesim, Vulbis, Ocre, Marfim, Cenouwa, Ébano, Kaliptus e companhia. Não há escada de degraus nem família com contrapartida para pesar. Se você aprendeu o jogo dos troféus no moderno, nada desse raciocínio se transfere para o Retro, e o contrário também não.</p>

<h2>Deixe o otimizador pesar a troca</h2>
<p>É um espaço em que a conta na mão desanda rápido, porque as contrapartidas não estão na mesma moeda que os ganhos: um PA vale o PM que ele custa? O bloqueio vale a fuga que ele tira? O otimizador já conhece cada candidato e cada penalidade colada nele, e os pesa pelas suas prioridades em vez de por uma tier list. Ajuste o que importa para você, rode e veja o que ele colocou nesses seis espaços.</p>

<p><em>Curioso sobre o que seus seis espaços deveriam levar? <a href="/setup/">Monte aqui.</a></em></p>
''',
            },
            'de': {
                'title': 'Dofus und Trophäen: wie du deine sechs Plätze füllst',
                'desc': "Sechs Plätze, und bis zu drei Familien streiten sich darum: Trophäen, Dofus und Prysmaradite. Was wohin gehört und was es dich kostet.",
                'lead': "Jeder Charakter hat sechs dieser Plätze, und im modernen Spiel sind sie die umkämpfteste Entscheidung deines Builds. Hier steht, was hineinkann und wie du wählst.",
                'body': '''
<h2>Sechs Plätze, drei Familien</h2>
<p>Dein Charakter trägt in jeder Version <strong>sechs</strong> dieser Plätze. Was hineindarf, trennt die Versionen. In Dofus 3, in der Beta und in Dofus 2 bewerben sich über dreihundert Gegenstände, verteilt auf drei Familien: <strong>Trophäen</strong>, die <strong>Dofus</strong> selbst und die <strong>Prysmaradite</strong>. Dofus Touch hat die Trophäen und die Dofus, mit eigenem Angebot, aber keine Prysmaradite.</p>

<h2>Trophäen: manche umsonst, manche mit Rechnung</h2>
<p>In [[slot-version]] kommen Trophäen in Stufen, und viele kosten nichts: ein [[name:12712]] (Stufe [[level:12712]]) gibt [[lines:12712]] und ein [[name:12713]] (Stufe [[level:12713]]) gibt [[lines:12713]], ohne etwas zurückzunehmen. Andere verlangen schon ab der ersten Stufe ihren Preis, und genau da tappen Spieler hinein: ein [[name:13748]] gibt <strong>[[lines:13748]]</strong>, und ein [[name:13829]] gibt <strong>[[lines:13829]]</strong>. Je höher die Stufe, desto mehr fordert so eine Trophäe zurück.[[if:34612]] Beschwörer haben ihre eigene: ein [[name:34612]] (Stufe [[level:34612]]) gibt [[lines:34612]].[[/if]][[if:34613]] Ein [[name:34613]] (Stufe [[level:34613]]) gibt [[lines:34613]].[[/if]][[if:34616]] Ein [[name:34616]] (Stufe [[level:34616]]) gibt [[lines:34616]], eine Trophäe zum Tragen und Farmen statt für Schaden.[[/if]][[trophy-condition]]</p>

<h2>Dofus[[if:22018]] und Prysmaradite[[/if]]: das teure Ende</h2>
<p>In [[slot-version]] sind die Dofus selbst breit statt spitz:</p>
<ul>
[[if:7115]]<li>ein [[name:7115]] gibt [[lines:7115]];</li>
[[/if]]<li>ein [[name:7043]] gibt [[lines:7043]].</li>
</ul>
<p>Sie sind die Belohnung sehr langer Questketten, und genau diese Breite rechtfertigt einen Platz.[[if:22018:lines]] Die Prysmaradite kehren zum Tauschhandel zurück: [[name:22018]] auf Stufe [[level:22018]] gibt <strong>[[lines:22018]]</strong>. Dieser Verlust ist keine Kleinigkeit, also muss sich ein Prysmaradit seinen Platz gegen ein Dofus verdienen, das dich nichts kostet.[[/if]][[if:22018:nolines]] In [[slot-version]] tragen die Prysmaradite keine Eigenschaftszeile: Jeder gibt stattdessen einen Effekt im Kampf, etwa [[name:22018]] (Stufe [[level:22018]]). Der Optimierer zählt Eigenschaften, also stehen diese Effekte nicht in seinen Summen, und ob einer einen Platz verdient, entscheidest du.[[/if]]</p>

<h2>Dofus Retro spielt ein deutlich einfacheres Spiel</h2>
<p>Retro hat <strong>weder Trophäen noch Prysmaradite</strong>. Seine sechs Plätze werden aus siebzehn Gegenständen gefüllt, zwölf davon die klassischen Dofus der Stufe 6: Smaragd, Türkis, Purpur, Vulbis, Ocker, Elfenbein, Cawwot, Ebenholz, Kalyptus und die übrigen. Keine Stufenleiter, keine Familie mit Gegenleistung zum Abwägen. Wer das Trophäenspiel im modernen Dofus gelernt hat, kann davon nichts nach Retro mitnehmen, und umgekehrt genauso wenig.</p>

<h2>Lass den Optimierer den Tausch abwägen</h2>
<p>Hier geht Kopfrechnen schnell schief, weil die Nachteile in einer anderen Währung stehen als die Gewinne: ist ein AP den BP wert, den er kostet? Ist Blocken das Ausweichen wert, das es nimmt? Der Optimierer kennt jeden Kandidaten und jeden Malus daran bereits und wägt sie nach deinen Prioritäten ab statt nach einer Tier-Liste. Stell ein, was dir wichtig ist, lass ihn laufen und schau, was er auf diese sechs Plätze gelegt hat.</p>

<p><em>Neugierig, was auf deine sechs Plätze gehört? <a href="/setup/">Bau es hier.</a></em></p>
''',
            },
        },
    },

    # ------------------------------------------------------------------ #
    # No transcendence runes on Touch and Retro
    'transcendence-runes': {
        'published': '2026-08-12',
        'version_groups': {'dofus2': 'dofus2', 'touch': 'touch', 'retro': 'retro'},
        'i18n_by_group': {
            'modern': {
                'en': {
                    'title': 'Transcendence runes: the sure bonus, and the way back',
                    'desc': 'Transcendence runes never fail and close an item to runes, but a New Leaf Orb can now undo one. When to spend a rune, and on what.',
                    'lead': 'A transcendence rune is the one forgemagie that cannot fail. It still closes the item to runes, but that is no longer final: a New Leaf Orb takes the item back to fresh rolls, transcendence included.',
                    'body': '''
<h2>What they are</h2>
<p>Transcendence runes add one bonus to an item at <strong>100% success</strong>. There is one for almost every useful line, over three ranks: Tra, Pa Tra and Ra Tra. Rank decides the size, so a Tra Int Rune gives +10 Intelligence, a Pa Tra Int Rune +15 and a Ra Tra Int Rune +20. You will find the four elements, Power, Vitality, damage and resistance per element, critical damage, AP and MP reduction and resistance, lock, dodge, initiative, pods and heals.</p>

<h2>The rules that still hold</h2>
<p>A transcendence rune only lands on a clean item: no line above its maximum roll, and no exotic line (the hunting line of a hunting weapon is allowed). The rune's weight, added to the weight the target line already carries, must also stay within 101. Once the rune is on, the item is <strong>closed to runes</strong>: no over, no fix, no further forgemagie with runes.</p>

<h2>The way back: a New Leaf Orb</h2>
<p>A transcended item is no longer set in stone. A <strong>New Leaf Orb</strong> now resets it completely, transcendence and all: the transcendence comes off, every characteristic line takes a new random roll between the item's minimum and maximum, and any element change on a weapon's damage, steal or heal lines is undone. What you get back is a fresh item that takes runes again, or a new transcendence. Each orb only resets items up to its own level, so a top-level piece needs a Masterly New Leaf Orb.</p>
<p>That makes the orb a way out, not a gift. It costs you the transcendence bonus and every roll on the item, the good ones included: a piece with perfect rolls loses them too.</p>

<h2>Which piece deserves one</h2>
<p>The natural target is still a piece you were going to leave alone: an item whose rolls are already good enough, or one where the over you wanted is too expensive to chase. Putting a rune on a piece you meant to over gives that over up for as long as the rune stays on.</p>
<p>Weight matters too. A Ra Tra rune is the heaviest of its family, and heavy runes are the expensive ones. If the +15 from a Pa Tra closes the gap you actually needed, the Ra Tra is money spent on a number you will not feel.</p>

<h2>Reading it as a budget</h2>
<p>See a transcendence rune as one guaranteed bonus per item, kept for as long as the item suits the build. If the build changes, the orb lets you start that piece over, at the price of the transcendence bonus and of the rolls. It still pays best at finishing a build: settle the build first, then transcend.</p>

<p><em>The <a href="/forgemagie/">forgemagie simulator</a> lists every rune by stat and refuses the ones your item cannot take. Not sure which piece is already final? <a href="/setup/">Solve the build first.</a></em></p>
''',
                },
                'fr': {
                    'title': 'Runes de transcendance : le bonus sûr, et le chemin du retour',
                    'desc': "Les runes de transcendance ne ratent jamais et ferment l'objet aux runes, mais un Orbe régénérant peut désormais tout défaire. Quand en poser une, et où.",
                    'lead': "Une rune de transcendance, c'est la seule forgemagie qui ne peut pas rater. Elle ferme toujours l'objet aux runes, mais ce n'est plus définitif : un Orbe régénérant ramène l'objet à des jets neufs, transcendance comprise.",
                    'body': '''
<h2>Ce que c'est</h2>
<p>Une rune de transcendance ajoute un bonus à un objet avec <strong>100 % de réussite</strong>. Il y en a une pour presque chaque ligne utile, en trois rangs : Ta, Pata et Rata. Le rang décide de la taille : la Rune Ta Ine donne +10 Intelligence, la Pata Ine +15 et la Rata Ine +20. On y trouve les quatre éléments, la Puissance, la Vitalité, les dommages et les résistances par élément, les dommages critiques, le retrait et la résistance PA et PM, le tacle, la fuite, l'initiative, les pods et les soins.</p>

<h2>Les règles qui tiennent toujours</h2>
<p>Une rune de transcendance ne se pose que sur un objet propre : aucune ligne au-dessus de son jet maximum, et aucune ligne exotique (la ligne de chasse d'une arme de chasse est permise). Le poids de la rune, ajouté au poids que porte déjà la ligne visée, doit aussi rester dans les 101. Une fois la rune posée, l'objet est <strong>fermé aux runes</strong> : plus d'over, plus de retouche, plus aucune forgemagie à la rune.</p>

<h2>Le chemin du retour : l'Orbe régénérant</h2>
<p>Un objet transcendé n'est plus figé pour de bon. Un <strong>Orbe régénérant</strong> le réinitialise désormais entièrement, même transcendé : la transcendance part, chaque ligne de caractéristique reçoit un nouveau jet entre le minimum et le maximum de l'objet, et les changements d'élément sur les lignes de dégâts, de vol et de soin d'une arme sont annulés. Tu récupères un objet neuf, qui reprend les runes, ou une nouvelle transcendance. Chaque orbe ne réinitialise que les objets jusqu'à son propre niveau : une pièce de haut niveau demande un Orbe régénérant magistral.</p>
<p>C'est une porte de sortie, pas un cadeau. Tu y laisses le bonus de transcendance et tous les jets de l'objet, les bons compris : une pièce aux jets parfaits les perd aussi.</p>

<h2>Quelle pièce mérite une rune</h2>
<p>La cible naturelle reste une pièce que tu comptais laisser tranquille : un objet dont les jets sont déjà assez bons, ou un objet dont l'over visé coûte trop cher à courir. Poser une rune sur une pièce que tu voulais overer, c'est renoncer à cet over tant que la rune reste en place.</p>
<p>Le poids compte aussi. Une Rata est la plus lourde de sa famille, et les runes lourdes sont les chères. Si les +15 d'une Pata comblent le trou dont tu avais vraiment besoin, la Rata est de l'argent mis dans un chiffre que tu ne sentiras pas.</p>

<h2>Le voir comme un budget</h2>
<p>Vois une rune de transcendance comme un bonus garanti par objet, que tu gardes tant que l'objet sert ton build. Si le build change, l'orbe te laisse repartir de zéro sur la pièce, au prix du bonus de transcendance et des jets. Elle reste surtout faite pour finir un build : fige le build d'abord, transcende ensuite.</p>

<p><em>Le <a href="/forgemagie/">simulateur de forgemagie</a> liste chaque rune par caractéristique et refuse celles que ton objet ne peut pas prendre. Tu ne sais pas quelle pièce est déjà définitive ? <a href="/setup/">Calcule le build d'abord.</a></em></p>
''',
                },
                'es': {
                    'title': 'Runas de trascendencia: el bonus seguro, y el camino de vuelta',
                    'desc': 'Las runas de trascendencia nunca fallan y cierran el objeto a las runas, pero un Orbe regenerativo ya puede deshacerlo. Cuándo gastar una, y en qué pieza.',
                    'lead': 'Una runa de trascendencia es la única forjamagia que no puede fallar. Sigue cerrando el objeto a las runas, pero ya no es definitivo: un Orbe regenerativo devuelve el objeto a tiradas nuevas, trascendencia incluida.',
                    'body': '''
<h2>Qué son</h2>
<p>Una runa de trascendencia añade un bonus a un objeto con <strong>100 % de éxito</strong>. Hay una para casi cada línea útil, en tres rangos: Ta, Buta y Suta. El rango decide el tamaño: la Runa Ta Inte da +10 de Inteligencia, la Buta Inte +15 y la Suta Inte +20. Están los cuatro elementos, la Potencia, la Vitalidad, los daños y las resistencias por elemento, los daños críticos, el retiro y la resistencia a PA y PM, el placaje, la huida, la iniciativa, los pods y las curas.</p>

<h2>Las reglas que siguen en pie</h2>
<p>Una runa de trascendencia solo entra en un objeto limpio: ninguna línea por encima de su tirada máxima y ninguna línea exótica (la línea de caza de un arma de caza sí se permite). El peso de la runa, sumado al peso que ya lleva la línea elegida, también tiene que quedarse en 101 o menos. Una vez puesta la runa, el objeto queda <strong>cerrado a las runas</strong>: ni over, ni retoque, ni más forjamagia con runas.</p>

<h2>El camino de vuelta: el Orbe regenerativo</h2>
<p>Un objeto trascendido ya no queda fijo para siempre. Un <strong>Orbe regenerativo</strong> ahora lo reinicia por completo, aunque esté trascendido: la trascendencia desaparece, cada línea de característica recibe una tirada nueva entre el mínimo y el máximo del objeto, y se anulan los cambios de elemento en las líneas de daño, robo y cura de un arma. Te queda un objeto nuevo, que vuelve a aceptar runas o una nueva trascendencia. Cada orbe solo reinicia objetos hasta su propio nivel, así que una pieza de nivel alto necesita un Orbe regenerativo magistral.</p>
<p>Es una salida, no un regalo. Pierdes el bonus de trascendencia y todas las tiradas del objeto, las buenas también: una pieza con tiradas perfectas las pierde igual.</p>

<h2>Qué pieza merece una</h2>
<p>El objetivo natural sigue siendo una pieza que ibas a dejar en paz: un objeto cuyas tiradas ya son suficientes, o uno cuyo over deseado sale demasiado caro de perseguir. Poner una runa en una pieza que querías overear es renunciar a ese over mientras la runa siga puesta.</p>
<p>El peso también cuenta. Una Suta es la más pesada de su familia, y las runas pesadas son las caras. Si los +15 de una Buta tapan el hueco que de verdad necesitabas, la Suta es dinero puesto en una cifra que no vas a notar.</p>

<h2>Verlo como un presupuesto</h2>
<p>Piensa en una runa de trascendencia como un bonus garantizado por objeto, que conservas mientras el objeto le sirva a tu build. Si el build cambia, el orbe te deja empezar la pieza de cero, a cambio del bonus de trascendencia y de las tiradas. Donde más rinde sigue siendo al rematar un build: cierra el build primero y trasciende después.</p>

<p><em>El <a href="/forgemagie/">simulador de forjamagia</a> lista cada runa por característica y rechaza las que tu objeto no puede aceptar. ¿No sabes qué pieza ya es definitiva? <a href="/setup/">Calcula el build primero.</a></em></p>
''',
                },
                'pt': {
                    'title': 'Runas de transcendência: o bônus garantido, e o caminho de volta',
                    'desc': 'As runas de transcendência nunca falham e fecham o item às runas, mas um Orbe regenerativo já pode desfazer isso. Quando gastar uma, e em que peça.',
                    'lead': 'Uma runa de transcendência é a única forjamagia que não pode falhar. Ela continua fechando o item às runas, mas já não é definitiva: um Orbe regenerativo devolve o item a valores novos, transcendência incluída.',
                    'body': '''
<h2>O que são</h2>
<p>Uma runa de transcendência acrescenta um bônus a um item com <strong>100% de sucesso</strong>. Há uma para quase cada linha útil, em três níveis: Ta, Pata e Rata. O nível decide o tamanho: a Runa Ta Int dá +10 de Inteligência, a Pata Int +15 e a Rata Int +20. Estão lá os quatro elementos, a Potência, a Vitalidade, os danos e as resistências por elemento, os danos críticos, a retirada e a resistência a PA e PM, o bloqueio, a fuga, a iniciativa, os pods e as curas.</p>

<h2>As regras que continuam</h2>
<p>Uma runa de transcendência só entra num item limpo: nenhuma linha acima do valor máximo e nenhuma linha exótica (a linha de caça de uma arma de caça é permitida). O peso da runa, somado ao peso que a linha visada já tem, também precisa ficar dentro dos 101. Assim que a runa entra, o item fica <strong>fechado às runas</strong>: nem over, nem retoque, nem mais forjamagia com runas.</p>

<h2>O caminho de volta: o Orbe regenerativo</h2>
<p>Um item transcendido já não fica fixo para sempre. Um <strong>Orbe regenerativo</strong> agora o reinicia por completo, mesmo transcendido: a transcendência sai, cada linha de atributo recebe um valor novo entre o mínimo e o máximo do item, e as mudanças de elemento nas linhas de dano, roubo e cura de uma arma são anuladas. Você fica com um item novo, que volta a aceitar runas ou uma nova transcendência. Cada orbe só reinicia itens até o seu próprio nível, então uma peça de nível alto precisa de um Orbe regenerativo magistral.</p>
<p>É uma saída, não um presente. Você perde o bônus de transcendência e todos os valores do item, os bons também: uma peça com valores perfeitos os perde do mesmo jeito.</p>

<h2>Que peça merece uma</h2>
<p>O alvo natural continua sendo uma peça que você ia deixar em paz: um item cujos valores já bastam, ou um cujo over desejado sai caro demais para perseguir. Colocar uma runa numa peça que você queria overar é abrir mão desse over enquanto a runa estiver lá.</p>
<p>O peso também conta. Uma Rata é a mais pesada da sua família, e as runas pesadas são as caras. Se os +15 de uma Pata tapam o buraco que você realmente tinha, a Rata é dinheiro posto num número que você não vai sentir.</p>

<h2>Encare como um orçamento</h2>
<p>Veja uma runa de transcendência como um bônus garantido por item, que você guarda enquanto o item servir ao seu build. Se o build mudar, o orbe deixa você recomeçar a peça do zero, ao preço do bônus de transcendência e dos valores. O melhor uso continua sendo no fim de um build: feche o build primeiro, transcenda depois.</p>

<p><em>O <a href="/forgemagie/">simulador de forjamagia</a> lista cada runa por característica e recusa as que o seu item não pode aceitar. Não sabe que peça já é definitiva? <a href="/setup/">Calcule o build primeiro.</a></em></p>
''',
                },
                'de': {
                    'title': 'Transzendenzrunen: der sichere Bonus, und der Weg zurück',
                    'desc': 'Transzendenzrunen scheitern nie und sperren das Item für Runen, doch eine Alles-auf-Anfang-Kristallkugel hebt das jetzt auf. Wann sich eine lohnt.',
                    'lead': 'Eine Transzendenzrune ist die einzige Schmiedmagie, die nicht scheitern kann. Sie sperrt das Item weiterhin für Runen, aber das ist nicht mehr endgültig: Eine Alles-auf-Anfang-Kristallkugel setzt das Item auf neue Würfe zurück, Transzendenz inklusive.',
                    'body': '''
<h2>Was sie sind</h2>
<p>Eine Transzendenzrune legt einen Bonus mit <strong>100 % Erfolg</strong> auf ein Item. Für fast jede nützliche Zeile gibt es eine, in drei Stufen: Tra, Pa-Tra und Ra-Tra. Die Stufe bestimmt die Größe: die Tra-Int-Rune gibt +10 Intelligenz, die Pa-Tra-Int-Rune +15 und die Ra-Tra-Int-Rune +20. Dabei sind die vier Elemente, Schlagkraft, Vitalität, Schaden und Resistenz je Element, kritischer Schaden, AP-Entzug und BP-Entzug samt Resistenz dagegen, Blocken, Ausweichen, Initiative, Pods und Heilung.</p>

<h2>Die Regeln, die bleiben</h2>
<p>Eine Transzendenzrune geht nur auf ein sauberes Item: keine Zeile über ihrem Maximalwurf und keine exotische Zeile (die Jagdzeile einer Jagdwaffe ist erlaubt). Das Gewicht der Rune plus das Gewicht, das die Zielzeile schon trägt, muss außerdem bei höchstens 101 bleiben. Sobald die Rune sitzt, ist das Item <strong>für Runen gesperrt</strong>: kein Over, keine Korrektur, keine Schmiedmagie mit Runen mehr.</p>

<h2>Der Weg zurück: die Alles-auf-Anfang-Kristallkugel</h2>
<p>Ein transzendiertes Item ist nicht mehr für immer festgelegt. Eine <strong>Alles-auf-Anfang-Kristallkugel</strong> setzt es jetzt vollständig zurück, auch mit Transzendenz: Die Transzendenz verschwindet, jede Eigenschaftszeile bekommt einen neuen Zufallswurf zwischen Minimum und Maximum des Items, und jede Elementänderung an den Schadens-, Raub- und Heilzeilen einer Waffe wird aufgehoben. Zurück bekommst du ein frisches Item, das wieder Runen nimmt oder eine neue Transzendenz. Jede Kugel setzt nur Items bis zu ihrer eigenen Stufe zurück, ein Teil auf hoher Stufe braucht also eine Mächtige Alles-auf-Anfang-Kristallkugel.</p>
<p>Damit ist die Kugel ein Ausweg, kein Geschenk. Sie kostet dich den Transzendenz-Bonus und jeden Wurf auf dem Item, auch die guten: Ein Teil mit perfekten Würfen verliert sie ebenfalls.</p>

<h2>Welches Teil eine verdient</h2>
<p>Das natürliche Ziel bleibt ein Teil, das du ohnehin in Ruhe lassen wolltest: eines, dessen Werte schon reichen, oder eines, dessen gewünschter Over zu teuer zu jagen ist. Wer eine Rune auf ein Teil setzt, das er overn wollte, verzichtet auf diesen Over, solange die Rune sitzt.</p>
<p>Auch das Gewicht zählt. Eine Ra-Tra-Rune ist die schwerste ihrer Familie, und schwere Runen sind die teuren. Wenn die +15 einer Pa-Tra-Rune die Lücke schließen, die dir wirklich gefehlt hat, ist die Ra-Tra-Rune Geld in einer Zahl, die du nicht spürst.</p>

<h2>Als Budget lesen</h2>
<p>Sieh eine Transzendenzrune als einen garantierten Bonus pro Item, den du behältst, solange das Item zum Build passt. Ändert sich der Build, lässt dich die Kugel das Teil neu beginnen, zum Preis des Transzendenz-Bonus und der Würfe. Am meisten bringt sie weiterhin zum Abschluss eines Builds: erst den Build festzurren, dann transzendieren.</p>

<p><em>Der <a href="/forgemagie/">Schmiedmagie-Simulator</a> listet jede Rune nach Wert und lehnt die ab, die dein Item nicht nehmen kann. Du weißt nicht, welches Teil schon endgültig ist? <a href="/setup/">Rechne zuerst den Build.</a></em></p>
''',
                },
            },
            'dofus2': {
                'en': {
                    'title': 'Transcendence runes: the last stat, and the last one you get',
                    'desc': 'Transcendence runes never fail, but they only land on an untouched item and they lock it forever. When to spend one, and on what.',
                    'lead': 'A transcendence rune is the one forgemagie that cannot fail. The price is that it goes on a clean item and closes it for good, so it is the last decision you make on a piece.',
                    'body': '''
<h2>What they are</h2>
<p>Transcendence runes add one bonus to an item at <strong>100% success</strong>. There are 81 of them on Dofus 2, over three ranks: Tra, Pa Tra and Ra Tra. Rank decides the size, so a Tra Int Rune gives +10 Intelligence, a Pa Tra Int Rune +15 and a Ra Tra Int Rune +20. Almost every useful line has one: the four elements, Power, Vitality, damage and resistance per element, critical damage, AP and MP reduction and resistance, lock, dodge, initiative, pods and heals.</p>

<h2>The two rules that decide everything</h2>
<p>A transcendence rune only lands on an item that has <strong>never been smithmagicked</strong>. If the piece already carries an over, the rune refuses it, and you have to strip the over first. And once the rune is on, the item is <strong>locked</strong>: no further forgemagie, ever. Not a smaller over, not a fix, nothing.</p>
<p>So the order is fixed. Either you forgemagie a piece and never transcend it, or you transcend it and never touch it again. There is no third path.</p>

<h2>Which piece deserves one</h2>
<p>Because the item has to be clean, the natural target is a piece you were going to leave alone: an item whose rolls are already good enough, or one where the over you wanted is too expensive to chase. Spending a rune on a piece you would have overed anyway costs you the over.</p>
<p>Weight matters too. A Ra Tra rune is the heaviest of its family, and heavy runes are the expensive ones. If the +15 from a Pa Tra closes the gap you actually needed, the Ra Tra is money spent on a number you will not feel.</p>

<h2>Reading it as a budget</h2>
<p>The honest way to see a transcendence rune is as one guaranteed bonus per item, bought once, never revisited. That makes it excellent at finishing a build and poor at experimenting with one. Settle the build first, then transcend.</p>

<p><em>The <a href="/forgemagie/">forgemagie simulator</a> lists every rune by stat and refuses the ones your item cannot take. Not sure which piece is already final? <a href="/setup/">Solve the build first.</a></em></p>
''',
                },
                'fr': {
                    'title': 'Runes de transcendance : le dernier stat, et le dernier choix',
                    'desc': 'Les runes de transcendance ne ratent jamais, mais elles ne se posent que sur un objet vierge et le verrouillent. Quand en dépenser une, et sur quoi.',
                    'lead': "Une rune de transcendance, c'est la seule forgemagie qui ne peut pas rater. Le prix : elle se pose sur un objet propre et le referme définitivement. C'est donc la dernière décision que tu prends sur une pièce.",
                    'body': '''
<h2>Ce que c'est</h2>
<p>Une rune de transcendance ajoute un bonus à un objet avec <strong>100 % de réussite</strong>. Il en existe 81 sur Dofus 2, réparties en trois rangs : Ta, Pata et Rata. Le rang décide de la taille : la Rune Ta Ine donne +10 Intelligence, la Pata Ine +15 et la Rata Ine +20. Presque toutes les lignes utiles y sont : les quatre éléments, la Puissance, la Vitalité, les dommages et les résistances par élément, les dommages critiques, le retrait et la résistance PA et PM, le tacle, la fuite, l'initiative, les pods et les soins.</p>

<h2>Les deux règles qui décident de tout</h2>
<p>Une rune de transcendance ne se pose que sur un objet <strong>jamais forgemagié</strong>. Si la pièce porte déjà un over, la rune la refuse : il faut d'abord retirer l'over. Et une fois la rune posée, l'objet est <strong>verrouillé</strong> : plus aucune forgemagie, jamais. Ni un petit over, ni une retouche, rien.</p>
<p>L'ordre est donc figé. Soit tu forgemagies une pièce et tu ne la transcendes jamais, soit tu la transcendes et tu n'y touches plus. Il n'y a pas de troisième voie.</p>

<h2>Quelle pièce mérite une rune</h2>
<p>Comme l'objet doit être vierge, la cible naturelle est une pièce que tu comptais laisser tranquille : un objet dont les jets sont déjà assez bons, ou un objet dont l'over visé coûte trop cher à courir. Dépenser une rune sur une pièce que tu aurais overée de toute façon, c'est perdre l'over.</p>
<p>Le poids compte aussi. Une Rata est la plus lourde de sa famille, et les runes lourdes sont les chères. Si les +15 d'une Pata comblent le trou dont tu avais vraiment besoin, la Rata est de l'argent mis dans un chiffre que tu ne sentiras pas.</p>

<h2>Le voir comme un budget</h2>
<p>La façon honnête de voir une rune de transcendance : un bonus garanti par objet, acheté une fois, jamais repris. Ça la rend excellente pour finir un build, et mauvaise pour en essayer un. Fige le build d'abord, transcende ensuite.</p>

<p><em>Le <a href="/forgemagie/">simulateur de forgemagie</a> liste chaque rune par caractéristique et refuse celles que ton objet ne peut pas prendre. Tu ne sais pas quelle pièce est déjà définitive ? <a href="/setup/">Calcule le build d'abord.</a></em></p>
''',
                },
                'es': {
                    'title': 'Runas de trascendencia: la última característica, y la última decisión',
                    'desc': 'Las runas de trascendencia nunca fallan, pero solo entran en un objeto virgen y lo bloquean. Cuándo gastar una, y en qué pieza.',
                    'lead': 'Una runa de trascendencia es la única forjamagia que no puede fallar. El precio: entra en un objeto limpio y lo cierra para siempre, así que es la última decisión que tomas sobre esa pieza.',
                    'body': '''
<h2>Qué son</h2>
<p>Una runa de trascendencia añade un bonus a un objeto con <strong>100 % de éxito</strong>. Hay 81 en Dofus 2, repartidas en tres rangos: Ta, Buta y Suta. El rango decide el tamaño: la Runa Ta Inte da +10 de Inteligencia, la Buta Inte +15 y la Suta Inte +20. Están casi todas las líneas útiles: los cuatro elementos, la Potencia, la Vitalidad, los daños y las resistencias por elemento, los daños críticos, la reducción y la resistencia a PA y PM, el placaje, la huida, la iniciativa, los pods y las curas.</p>

<h2>Las dos reglas que lo deciden todo</h2>
<p>Una runa de trascendencia solo entra en un objeto <strong>nunca forjamagiado</strong>. Si la pieza ya lleva un over, la runa la rechaza: primero hay que quitar el over. Y una vez puesta la runa, el objeto queda <strong>bloqueado</strong>: nada de forjamagia, nunca más. Ni un over pequeño, ni un retoque, nada.</p>
<p>El orden queda fijo. O forjamagias una pieza y no la transciendes nunca, o la transciendes y no la vuelves a tocar. No hay tercera vía.</p>

<h2>Qué pieza merece una</h2>
<p>Como el objeto tiene que estar limpio, el objetivo natural es una pieza que ibas a dejar en paz: un objeto cuyas tiradas ya son suficientes, o uno cuyo over deseado sale demasiado caro de perseguir. Gastar una runa en una pieza que ibas a overear de todos modos es perder el over.</p>
<p>El peso también cuenta. Una Suta es la más pesada de su familia, y las runas pesadas son las caras. Si los +15 de una Buta tapan el hueco que de verdad necesitabas, la Suta es dinero puesto en una cifra que no vas a notar.</p>

<h2>Verlo como un presupuesto</h2>
<p>La forma honesta de ver una runa de trascendencia: un bonus garantizado por objeto, comprado una vez y nunca revisado. Eso la hace excelente para rematar un build y mala para experimentar con ella. Cierra el build primero y transciende después.</p>

<p><em>El <a href="/forgemagie/">simulador de forjamagia</a> lista cada runa por característica y rechaza las que tu objeto no puede aceptar. ¿No sabes qué pieza ya es definitiva? <a href="/setup/">Calcula el build primero.</a></em></p>
''',
                },
                'pt': {
                    'title': 'Runas de transcendência: o último atributo, e a última decisão',
                    'desc': 'As runas de transcendência nunca falham, mas só entram num item virgem e o bloqueiam. Quando gastar uma, e em que peça.',
                    'lead': 'Uma runa de transcendência é a única forjamagia que não pode falhar. O preço: ela entra num item limpo e o fecha de vez, então é a última decisão que você toma sobre aquela peça.',
                    'body': '''
<h2>O que são</h2>
<p>Uma runa de transcendência acrescenta um bônus a um item com <strong>100% de sucesso</strong>. Existem 81 no Dofus 2, em três níveis: Ta, Pata e Rata. O nível decide o tamanho: a Runa Ta Int dá +10 de Inteligência, a Pata Int +15 e a Rata Int +20. Estão lá quase todas as linhas úteis: os quatro elementos, a Potência, a Vitalidade, os danos e as resistências por elemento, os danos críticos, a retirada e a resistência a PA e PM, o bloqueio, a fuga, a iniciativa, os pods e as curas.</p>

<h2>As duas regras que decidem tudo</h2>
<p>Uma runa de transcendência só entra num item <strong>nunca forjamagiado</strong>. Se a peça já tem um over, a runa recusa: é preciso tirar o over primeiro. E assim que a runa entra, o item fica <strong>bloqueado</strong>: nunca mais nenhuma forjamagia. Nem um over pequeno, nem um retoque, nada.</p>
<p>A ordem fica fixa. Ou você forjamagia uma peça e nunca a transcende, ou transcende e não mexe mais nela. Não há terceira via.</p>

<h2>Que peça merece uma</h2>
<p>Como o item precisa estar limpo, o alvo natural é uma peça que você ia deixar em paz: um item cujos valores já bastam, ou um cujo over desejado sai caro demais para perseguir. Gastar uma runa numa peça que você ia overar de qualquer forma é perder o over.</p>
<p>O peso também conta. Uma Rata é a mais pesada da sua família, e as runas pesadas são as caras. Se os +15 de uma Pata tapam o buraco que você realmente tinha, a Rata é dinheiro posto num número que você não vai sentir.</p>

<h2>Encare como um orçamento</h2>
<p>A forma honesta de ver uma runa de transcendência: um bônus garantido por item, comprado uma vez e nunca revisto. Isso a torna excelente para terminar um build e ruim para experimentar com ele. Feche o build primeiro, transcenda depois.</p>

<p><em>O <a href="/forgemagie/">simulador de forjamagia</a> lista cada runa por característica e recusa as que o seu item não pode aceitar. Não sabe que peça já é definitiva? <a href="/setup/">Calcule o build primeiro.</a></em></p>
''',
                },
                'de': {
                    'title': 'Transzendenzrunen: der letzte Wert, und die letzte Entscheidung',
                    'desc': 'Transzendenzrunen scheitern nie, gehen aber nur auf ein unberührtes Item und sperren es danach. Wann sich eine lohnt, und auf welchem Teil.',
                    'lead': 'Eine Transzendenzrune ist die einzige Schmiedmagie, die nicht scheitern kann. Der Preis: Sie geht auf ein sauberes Item und schließt es endgültig ab. Sie ist also die letzte Entscheidung für dieses Teil.',
                    'body': '''
<h2>Was sie sind</h2>
<p>Eine Transzendenzrune legt einen Bonus mit <strong>100 % Erfolg</strong> auf ein Item. In Dofus 2 gibt es 81 davon, in drei Stufen: Tra, Pa-Tra und Ra-Tra. Die Stufe bestimmt die Größe: die Tra-Int-Rune gibt +10 Intelligenz, die Pa-Tra-Int-Rune +15 und die Ra-Tra-Int-Rune +20. Fast jede nützliche Zeile ist dabei: die vier Elemente, Schlagkraft, Vitalität, Schaden und Resistenz je Element, kritischer Schaden, AP-Entzug und BP-Entzug samt Resistenz dagegen, Blocken, Ausweichen, Initiative, Pods und Heilung.</p>

<h2>Die zwei Regeln, an denen alles hängt</h2>
<p>Eine Transzendenzrune geht nur auf ein Item, das <strong>nie mit Schmiedmagie bearbeitet</strong> wurde. Trägt das Teil schon einen Over, verweigert die Rune den Dienst: erst muss der Over runter. Und sobald die Rune sitzt, ist das Item <strong>gesperrt</strong>: keine Schmiedmagie mehr, nie wieder. Kein kleiner Over, keine Korrektur, nichts.</p>
<p>Die Reihenfolge steht damit fest. Entweder du bearbeitest ein Teil mit Schmiedmagie und transzendierst es nie, oder du transzendierst es und rührst es nicht mehr an. Einen dritten Weg gibt es nicht.</p>

<h2>Welches Teil eine verdient</h2>
<p>Weil das Item sauber sein muss, ist das natürliche Ziel ein Teil, das du ohnehin in Ruhe lassen wolltest: eines, dessen Werte schon reichen, oder eines, dessen gewünschter Over zu teuer zu jagen ist. Eine Rune auf ein Teil zu setzen, das du sowieso geovert hättest, kostet dich den Over.</p>
<p>Auch das Gewicht zählt. Eine Ra-Tra-Rune ist die schwerste ihrer Familie, und schwere Runen sind die teuren. Wenn die +15 einer Pa-Tra-Rune die Lücke schließen, die dir wirklich gefehlt hat, ist die Ra-Tra-Rune Geld in einer Zahl, die du nicht spürst.</p>

<h2>Als Budget lesen</h2>
<p>Ehrlich betrachtet ist eine Transzendenzrune ein garantierter Bonus pro Item, einmal gekauft und nie wieder angefasst. Das macht sie stark zum Abschließen eines Builds und schwach zum Ausprobieren. Erst den Build festzurren, dann transzendieren.</p>

<p><em>Der <a href="/forgemagie/">Schmiedmagie-Simulator</a> listet jede Rune nach Wert und lehnt die ab, die dein Item nicht nehmen kann. Du weißt nicht, welches Teil schon endgültig ist? <a href="/setup/">Rechne zuerst den Build.</a></em></p>
''',
                },
            },
            'touch': {
                'en': {
                    'title': 'Transcendence runes on Dofus Touch: why you will not find them',
                    'desc': 'Dofus Touch has no transcendence runes. Its end game is classic smithmagic with its own rune weights. What that changes for your build.',
                    'lead': 'If you came looking for transcendence runes on Touch, the short answer is that they do not exist here. Touch froze its own branch of the game before that system arrived.',
                    'body': '''
<h2>They are a modern-client system</h2>
<p>Transcendence runes belong to Dofus 3, the beta and Dofus 2. Dofus Touch split off earlier and is balanced on its own, so its smithmagic has no 100% guaranteed rune and no lock. Nothing on Touch closes an item permanently.</p>

<h2>What Touch has instead</h2>
<p>On Touch the end game is classic smithmagic: you push a line with runes, you accept a failure rate, and you can keep going as long as the item survives. That is slower and riskier than a guaranteed bonus, but it is also reversible line by line, which transcendence never is. A Touch item is never final.</p>

<h2>What it changes for your build</h2>
<p>Practically, it means you can gear first and refine forever. There is no piece you have to leave untouched, and no decision you cannot walk back. Plan your overs around what you can afford to fail, not around a one-shot purchase.</p>

<p><em>The <a href="/touch/forgemagie/">Touch forgemagie simulator</a> uses the Touch rune weights, not the modern ones. Curious how the versions differ? <a href="/guides/versions-explained/">Here is the map.</a></em></p>
''',
                },
                'fr': {
                    'title': 'Runes de transcendance sur Dofus Touch : pourquoi tu ne les trouveras pas',
                    'desc': "Dofus Touch n'a pas de runes de transcendance. Son end game, c'est la forgemagie classique avec ses propres poids. Ce que ça change pour ton build.",
                    'lead': "Si tu cherches les runes de transcendance sur Touch, la réponse courte est qu'elles n'existent pas ici. Touch a gelé sa propre branche du jeu avant l'arrivée de ce système.",
                    'body': '''
<h2>C'est un système du client moderne</h2>
<p>Les runes de transcendance appartiennent à Dofus 3, à la bêta et à Dofus 2. Dofus Touch s'est séparé plus tôt et s'équilibre à part : sa forgemagie n'a aucune rune garantie à 100 % et aucun verrou. Rien, sur Touch, ne referme un objet définitivement.</p>

<h2>Ce que Touch a à la place</h2>
<p>Sur Touch, l'end game c'est la forgemagie classique : tu pousses une ligne à coups de runes, tu acceptes un taux d'échec, et tu peux continuer tant que l'objet tient. C'est plus lent et plus risqué qu'un bonus garanti, mais c'est aussi réversible ligne par ligne, ce que la transcendance n'est jamais. Un objet Touch n'est jamais fini.</p>

<h2>Ce que ça change pour ton build</h2>
<p>Concrètement, tu peux t'équiper d'abord et affiner sans fin. Aucune pièce que tu dois laisser vierge, aucune décision sur laquelle tu ne peux pas revenir. Planifie tes overs selon ce que tu peux te permettre de rater, pas selon un achat unique.</p>

<p><em>Le <a href="/touch/forgemagie/">simulateur de forgemagie Touch</a> utilise les poids de runes de Touch, pas ceux du moderne. Tu veux voir ce qui sépare les versions ? <a href="/guides/versions-explained/">La carte est ici.</a></em></p>
''',
                },
                'es': {
                    'title': 'Runas de trascendencia en Dofus Touch: por qué no las vas a encontrar',
                    'desc': 'Dofus Touch no tiene runas de trascendencia. Su end game es la forjamagia clásica con sus propios pesos. Qué cambia eso para tu build.',
                    'lead': 'Si viniste buscando runas de trascendencia en Touch, la respuesta corta es que aquí no existen. Touch congeló su propia rama del juego antes de que llegara ese sistema.',
                    'body': '''
<h2>Es un sistema del cliente moderno</h2>
<p>Las runas de trascendencia son de Dofus 3, de la beta y de Dofus 2. Dofus Touch se separó antes y se equilibra por su cuenta: su forjamagia no tiene ninguna runa garantizada al 100 % ni ningún bloqueo. En Touch nada cierra un objeto para siempre.</p>

<h2>Qué tiene Touch en su lugar</h2>
<p>En Touch el end game es la forjamagia clásica: empujas una línea a base de runas, aceptas un porcentaje de fallo y puedes seguir mientras el objeto aguante. Es más lento y más arriesgado que un bonus garantizado, pero también es reversible línea a línea, cosa que la trascendencia nunca es. Un objeto de Touch nunca está terminado.</p>

<h2>Qué cambia para tu build</h2>
<p>En la práctica, puedes equiparte primero y pulir sin final. No hay ninguna pieza que debas dejar virgen, ni ninguna decisión sobre la que no puedas volver. Planifica tus overs según lo que puedas permitirte fallar, no según una compra única.</p>

<p><em>El <a href="/touch/forgemagie/">simulador de forjamagia de Touch</a> usa los pesos de runas de Touch, no los modernos. ¿Quieres ver qué separa a las versiones? <a href="/guides/versions-explained/">El mapa está aquí.</a></em></p>
''',
                },
                'pt': {
                    'title': 'Runas de transcendência no Dofus Touch: por que você não vai encontrá-las',
                    'desc': 'O Dofus Touch não tem runas de transcendência. O seu end game é a forjamagia clássica com pesos próprios. O que isso muda no seu build.',
                    'lead': 'Se você veio procurar runas de transcendência no Touch, a resposta curta é que aqui elas não existem. O Touch congelou o seu próprio ramo do jogo antes de esse sistema chegar.',
                    'body': '''
<h2>É um sistema do cliente moderno</h2>
<p>As runas de transcendência são do Dofus 3, do beta e do Dofus 2. O Dofus Touch se separou antes e é equilibrado à parte: a sua forjamagia não tem nenhuma runa garantida a 100% nem nenhum bloqueio. No Touch nada fecha um item para sempre.</p>

<h2>O que o Touch tem em vez disso</h2>
<p>No Touch o end game é a forjamagia clássica: você empurra uma linha à custa de runas, aceita uma taxa de falha e pode continuar enquanto o item aguentar. É mais lento e mais arriscado do que um bônus garantido, mas também é reversível linha a linha, coisa que a transcendência nunca é. Um item do Touch nunca está acabado.</p>

<h2>O que muda no seu build</h2>
<p>Na prática, você pode se equipar primeiro e afinar sem fim. Não há nenhuma peça que você tenha de deixar virgem, nem nenhuma decisão sem volta. Planeje os seus overs pelo que você pode se dar ao luxo de falhar, não por uma compra única.</p>

<p><em>O <a href="/touch/forgemagie/">simulador de forjamagia do Touch</a> usa os pesos de runas do Touch, não os modernos. Quer ver o que separa as versões? <a href="/guides/versions-explained/">O mapa está aqui.</a></em></p>
''',
                },
                'de': {
                    'title': 'Transzendenzrunen auf Dofus Touch: warum du sie nicht findest',
                    'desc': 'Dofus Touch hat keine Transzendenzrunen. Sein Endgame ist klassische Schmiedmagie mit eigenen Gewichten. Was das für deinen Build ändert.',
                    'lead': 'Wenn du wegen Transzendenzrunen auf Touch hier bist: Die kurze Antwort ist, dass es sie hier nicht gibt. Touch hat seinen eigenen Zweig des Spiels eingefroren, bevor dieses System kam.',
                    'body': '''
<h2>Ein System des modernen Clients</h2>
<p>Transzendenzrunen gehören zu Dofus 3, zur Beta und zu Dofus 2. Dofus Touch hat sich früher abgespalten und wird getrennt ausbalanciert: Seine Schmiedmagie kennt keine Rune mit 100 % Erfolg und keine Sperre. Auf Touch schließt nichts ein Item endgültig ab.</p>

<h2>Was Touch stattdessen hat</h2>
<p>Auf Touch ist das Endgame klassische Schmiedmagie: Du treibst eine Zeile mit Runen hoch, nimmst eine Fehlerquote in Kauf und kannst weitermachen, solange das Item durchhält. Das ist langsamer und riskanter als ein garantierter Bonus, dafür Zeile für Zeile umkehrbar, was Transzendenz nie ist. Ein Touch-Item ist nie fertig.</p>

<h2>Was das für deinen Build ändert</h2>
<p>Praktisch heißt das: erst ausrüsten, dann endlos verfeinern. Es gibt kein Teil, das du unberührt lassen musst, und keine Entscheidung ohne Rückweg. Plane deine Over nach dem, was du dir zu verpatzen leisten kannst, nicht nach einem einmaligen Kauf.</p>

<p><em>Der <a href="/touch/forgemagie/">Touch-Schmiedmagie-Simulator</a> nutzt die Runengewichte von Touch, nicht die modernen. Neugierig, was die Versionen trennt? <a href="/guides/versions-explained/">Hier ist die Übersicht.</a></em></p>
''',
                },
            },
            'retro': {
                'en': {
                    'title': 'Transcendence runes on Dofus Retro: they do not exist in 1.29',
                    'desc': 'Dofus Retro is the 1.29 game, from long before transcendence runes. Its smithmagic is the original one. What that means when you gear up.',
                    'lead': 'Transcendence runes are not part of Dofus Retro. The 1.29 client predates them by years, and its smithmagic is the original system, with none of the modern safety nets.',
                    'body': '''
<h2>Retro is the older game, not a lighter one</h2>
<p>Dofus Retro is 1.29, frozen deliberately. Transcendence runes arrived on the modern client long after that point, so there is nothing to look for here: no guaranteed rune, no locked item, no permanent bonus bought in one go.</p>

<h2>What smithmagic is on 1.29</h2>
<p>Retro keeps the original system: runes, a real failure rate, and an item that degrades when you push it too far. Every point above the natural roll is paid for in attempts, and nothing about it is guaranteed. That is the whole game on 1.29, and it is why era gear stays valuable.</p>

<h2>What it means for your build</h2>
<p>Since no bonus is ever locked in, the decision that matters on Retro is which base item to chase, not which rune to finish it with. Get the piece and the rolls right first; the rest is patience.</p>

<p><em>The <a href="/retro/forgemagie/">Retro forgemagie simulator</a> runs on the 1.29 rules. Want the full picture of what separates the versions? <a href="/guides/versions-explained/">Start here.</a></em></p>
''',
                },
                'fr': {
                    'title': "Runes de transcendance sur Dofus Retro : elles n'existent pas en 1.29",
                    'desc': "Dofus Retro, c'est le jeu 1.29, bien avant les runes de transcendance. Sa forgemagie est celle d'origine. Ce que ça implique quand tu t'équipes.",
                    'lead': "Les runes de transcendance ne font pas partie de Dofus Retro. Le client 1.29 leur est antérieur de plusieurs années, et sa forgemagie est le système d'origine, sans aucun des filets modernes.",
                    'body': '''
<h2>Retro est le jeu plus ancien, pas une version allégée</h2>
<p>Dofus Retro, c'est la 1.29, gelée volontairement. Les runes de transcendance sont arrivées sur le client moderne bien après : il n'y a donc rien à chercher ici. Pas de rune garantie, pas d'objet verrouillé, pas de bonus définitif acheté d'un coup.</p>

<h2>Ce qu'est la forgemagie en 1.29</h2>
<p>Retro garde le système d'origine : des runes, un vrai taux d'échec, et un objet qui se dégrade quand tu le pousses trop loin. Chaque point au-dessus du jet naturel se paie en tentatives, et rien n'y est garanti. C'est tout le jeu en 1.29, et c'est pour ça que l'équipement d'époque garde sa valeur.</p>

<h2>Ce que ça veut dire pour ton build</h2>
<p>Comme aucun bonus n'est jamais figé, la décision qui compte sur Retro, c'est quel objet de base courir, pas quelle rune viendra le finir. Trouve la bonne pièce et les bons jets d'abord ; le reste, c'est de la patience.</p>

<p><em>Le <a href="/retro/forgemagie/">simulateur de forgemagie Retro</a> tourne sur les règles 1.29. Tu veux le tableau complet de ce qui sépare les versions ? <a href="/guides/versions-explained/">Commence ici.</a></em></p>
''',
                },
                'es': {
                    'title': 'Runas de trascendencia en Dofus Retro: no existen en 1.29',
                    'desc': 'Dofus Retro es el juego 1.29, mucho antes de las runas de trascendencia. Su forjamagia es la original. Qué implica eso cuando te equipas.',
                    'lead': 'Las runas de trascendencia no forman parte de Dofus Retro. El cliente 1.29 es años anterior, y su forjamagia es el sistema original, sin ninguna de las redes de seguridad modernas.',
                    'body': '''
<h2>Retro es el juego antiguo, no una versión recortada</h2>
<p>Dofus Retro es la 1.29, congelada a propósito. Las runas de trascendencia llegaron al cliente moderno mucho después, así que aquí no hay nada que buscar: ninguna runa garantizada, ningún objeto bloqueado, ningún bonus definitivo comprado de una vez.</p>

<h2>Qué es la forjamagia en 1.29</h2>
<p>Retro conserva el sistema original: runas, un porcentaje de fallo real y un objeto que se degrada cuando lo empujas demasiado. Cada punto por encima de la tirada natural se paga en intentos, y nada está garantizado. Ese es todo el juego en 1.29, y por eso el equipo de época mantiene su valor.</p>

<h2>Qué significa para tu build</h2>
<p>Como ningún bonus queda fijado nunca, la decisión que importa en Retro es qué objeto base perseguir, no con qué runa rematarlo. Acierta primero con la pieza y con las tiradas; lo demás es paciencia.</p>

<p><em>El <a href="/retro/forgemagie/">simulador de forjamagia de Retro</a> corre con las reglas 1.29. ¿Quieres el cuadro completo de lo que separa a las versiones? <a href="/guides/versions-explained/">Empieza aquí.</a></em></p>
''',
                },
                'pt': {
                    'title': 'Runas de transcendência no Dofus Retro: não existem no 1.29',
                    'desc': 'O Dofus Retro é o jogo 1.29, muito antes das runas de transcendência. A sua forjamagia é a original. O que isso implica quando você se equipa.',
                    'lead': 'As runas de transcendência não fazem parte do Dofus Retro. O cliente 1.29 é anterior em vários anos, e a sua forjamagia é o sistema original, sem nenhuma das redes de segurança modernas.',
                    'body': '''
<h2>O Retro é o jogo antigo, não uma versão reduzida</h2>
<p>O Dofus Retro é o 1.29, congelado de propósito. As runas de transcendência chegaram ao cliente moderno muito depois, então aqui não há nada para procurar: nenhuma runa garantida, nenhum item bloqueado, nenhum bônus definitivo comprado de uma vez.</p>

<h2>O que é a forjamagia no 1.29</h2>
<p>O Retro mantém o sistema original: runas, uma taxa de falha real e um item que se degrada quando você força demais. Cada ponto acima do valor natural se paga em tentativas, e nada é garantido. É esse o jogo todo no 1.29, e é por isso que o equipamento da época mantém o valor.</p>

<h2>O que significa para o seu build</h2>
<p>Como nenhum bônus fica fixo, a decisão que conta no Retro é que item base perseguir, não com que runa terminá-lo. Acerte primeiro na peça e nos valores; o resto é paciência.</p>

<p><em>O <a href="/retro/forgemagie/">simulador de forjamagia do Retro</a> roda com as regras 1.29. Quer o quadro completo do que separa as versões? <a href="/guides/versions-explained/">Comece aqui.</a></em></p>
''',
                },
                'de': {
                    'title': 'Transzendenzrunen auf Dofus Retro: in 1.29 gibt es sie nicht',
                    'desc': 'Dofus Retro ist das Spiel 1.29, lange vor den Transzendenzrunen. Seine Schmiedmagie ist die ursprüngliche. Was das beim Ausrüsten bedeutet.',
                    'lead': 'Transzendenzrunen gehören nicht zu Dofus Retro. Der Client 1.29 ist Jahre älter, und seine Schmiedmagie ist das ursprüngliche System, ohne die modernen Sicherheitsnetze.',
                    'body': '''
<h2>Retro ist das ältere Spiel, keine abgespeckte Fassung</h2>
<p>Dofus Retro ist 1.29, absichtlich eingefroren. Transzendenzrunen kamen erst lange danach auf den modernen Client, hier gibt es also nichts zu suchen: keine garantierte Rune, kein gesperrtes Item, keinen dauerhaften Bonus auf einen Schlag.</p>

<h2>Was Schmiedmagie in 1.29 ist</h2>
<p>Retro behält das ursprüngliche System: Runen, eine echte Fehlerquote und ein Item, das leidet, wenn du es zu weit treibst. Jeder Punkt über dem natürlichen Wurf wird in Versuchen bezahlt, und garantiert ist nichts. Das ist das ganze Spiel in 1.29, und deshalb behält die Ausrüstung der Epoche ihren Wert.</p>

<h2>Was das für deinen Build bedeutet</h2>
<p>Weil nie ein Bonus festgeschrieben wird, zählt auf Retro die Frage, welchem Grundteil du nachjagst, nicht welche Rune es abschließt. Erst das Teil und die Würfe treffen, der Rest ist Geduld.</p>

<p><em>Der <a href="/retro/forgemagie/">Retro-Schmiedmagie-Simulator</a> läuft nach den Regeln von 1.29. Willst du das ganze Bild der Unterschiede? <a href="/guides/versions-explained/">Fang hier an.</a></em></p>
''',
                },
            },
        },
    },

    # ------------------------------------------------------------------ #
    # Retro has no AP/MP/range limitation, so no 12 AP turn cap
    'best-turn-damage': {
        'published': '2026-08-12',
        'version_groups': {'dofus2': 'dofus2', 'retro': 'retro'},
        'i18n_by_group': {
            'modern': {
                'en': {
                    'title': 'Best turn this turn: what the damage number really counts',
                    'desc': 'The spells page totals the hardest turn your build can cast. Here is what goes into that number, and what it deliberately leaves out.',
                    'lead': 'On the spells page of a build, the Fashionista works out the hardest single turn you could cast and shows the total. It is a useful number as long as you know what it does and does not count.',
                    'body': '''
<h2>What it searches</h2>
<p>The panel takes your AP for the turn and tries every combination of your damage spells, up to eight casts deep, keeping the one that deals the most. It is a real search, not a rule of thumb: it will happily find that casting a cheap spell three times beats casting your signature spell once.</p>

<h2>The AP it starts from</h2>
<p>A character begins a turn with <strong>6 AP</strong>, 7 from level 100, and your gear adds to that. The total is capped at <strong>12</strong>, so once your build is there the panel has nothing more to spend, no matter what else you stack. If your combo needs a breakpoint, lock the AP rather than weighting it: see <a href="/guides/ap-mp-range-caps/">the caps guide</a>.</p>

<h2>The limits it respects</h2>
<p>Each spell carries its own cast cost and its own limits, and the search honours all of them: how many times per turn it can be cast, how many times on the same target, and whether it goes on cooldown. A spell capped at two casts per turn is never counted three times, which is exactly the mistake a mental estimate makes.</p>

<h2>What it does not model</h2>
<p>It is one turn against one target, with no positioning, no line of sight and no enemy resistance. Buffs are yours to declare: tick the boosts you actually expect to have and the panel recomputes, so a build that snowballs through a first buff spell can show its real total. Treat the number as a ceiling for comparing two builds, not as a promise about a fight.</p>

<p><em>Change your gear and the turn changes with it. <a href="/setup/">Solve a build</a> and open its spells page to see yours.</em></p>
''',
                },
                'fr': {
                    'title': 'Meilleur tour : ce que le chiffre compte vraiment',
                    'desc': "La page des sorts calcule le tour le plus violent que ton build peut sortir. Voici ce qui entre dans ce chiffre, et ce qu'il laisse volontairement de côté.",
                    'lead': "Sur la page des sorts d'un build, Dofus Fashionista cherche le tour le plus violent que tu pourrais lancer et en affiche le total. C'est un chiffre utile, à condition de savoir ce qu'il compte et ce qu'il ne compte pas.",
                    'body': '''
<h2>Ce que le site cherche</h2>
<p>Le panneau prend tes PA du tour et essaie toutes les combinaisons de tes sorts de dégâts, jusqu'à huit lancers de profondeur, en gardant celle qui tape le plus fort. C'est une vraie recherche, pas une estimation à la louche : elle trouvera sans problème qu'enchaîner trois fois un petit sort bat un lancer de ton sort signature.</p>

<h2>Les PA de départ</h2>
<p>Un personnage commence son tour avec <strong>6 PA</strong>, 7 à partir du niveau 100, et ton stuff s'ajoute. Le total est plafonné à <strong>12</strong> : dès que ton build y est, le panneau n'a plus rien de plus à dépenser, quoi que tu empiles derrière. Si ton combo a besoin d'un palier, verrouille les PA au lieu de les pondérer, voir <a href="/guides/ap-mp-range-caps/">le guide des plafonds</a>.</p>

<h2>Les limites respectées</h2>
<p>Chaque sort porte son coût et ses propres limites, et la recherche les respecte toutes : combien de fois par tour, combien de fois sur la même cible, et s'il part en relance. Un sort limité à deux lancers par tour n'est jamais compté trois fois, ce qui est précisément l'erreur que fait une estimation de tête.</p>

<h2>Ce que le calcul laisse de côté</h2>
<p>C'est un tour, sur une cible, sans placement, sans ligne de vue et sans résistance adverse. Les boosts, c'est toi qui les déclares : coche ceux que tu comptes vraiment avoir et le panneau recalcule, pour qu'un build qui snowball après un premier sort de buff montre son vrai total. Prends le chiffre comme un plafond pour comparer deux builds, pas comme une promesse sur un combat.</p>

<p><em>Change ton stuff et le tour change avec. <a href="/setup/">Calcule un build</a> et ouvre sa page de sorts pour voir le tien.</em></p>
''',
                },
                'es': {
                    'title': 'Mejor turno: qué cuenta de verdad esa cifra de daño',
                    'desc': 'La página de hechizos calcula el turno más fuerte que tu build puede lanzar. Esto es lo que entra en la cifra, y lo que deja fuera a propósito.',
                    'lead': 'En la página de hechizos de un build, Dofus Fashionista busca el turno más fuerte que podrías lanzar y muestra el total. Es una cifra útil siempre que sepas qué cuenta y qué no.',
                    'body': '''
<h2>Qué busca</h2>
<p>El panel toma tus PA del turno y prueba todas las combinaciones de tus hechizos de daño, hasta ocho lanzamientos de profundidad, y se queda con la que más pega. Es una búsqueda de verdad, no una regla aproximada: encontrará sin problema que encadenar tres veces un hechizo barato supera un lanzamiento de tu hechizo estrella.</p>

<h2>Los PA de los que parte</h2>
<p>Un personaje empieza el turno con <strong>6 PA</strong>, 7 a partir del nivel 100, y tu equipo se suma. El total está limitado a <strong>12</strong>: en cuanto tu build llega ahí, el panel ya no tiene más que gastar, apiles lo que apiles. Si tu combo necesita un umbral, bloquea los PA en vez de ponderarlos, mira <a href="/guides/ap-mp-range-caps/">la guía de límites</a>.</p>

<h2>Los límites que respeta</h2>
<p>Cada hechizo lleva su coste y sus propios límites, y la búsqueda los respeta todos: cuántas veces por turno, cuántas sobre el mismo objetivo y si entra en reutilización. Un hechizo limitado a dos lanzamientos por turno nunca se cuenta tres veces, que es justo el error que comete un cálculo mental.</p>

<h2>Qué no modela</h2>
<p>Es un turno, contra un objetivo, sin posicionamiento, sin línea de visión y sin resistencia enemiga. Los bonus los declaras tú: marca los que esperas tener de verdad y el panel recalcula, para que un build que crece tras un primer hechizo de mejora enseñe su total real. Toma la cifra como un techo para comparar dos builds, no como una promesa sobre un combate.</p>

<p><em>Cambia el equipo y el turno cambia con él. <a href="/setup/">Calcula un build</a> y abre su página de hechizos para ver el tuyo.</em></p>
''',
                },
                'pt': {
                    'title': 'Melhor turno: o que o número de dano conta mesmo',
                    'desc': 'A página de feitiços calcula o turno mais forte que o seu build consegue lançar. Veja o que entra no número, e o que fica de fora de propósito.',
                    'lead': 'Na página de feitiços de um build, o Fashionista procura o turno mais forte que você poderia lançar e mostra o total. É um número útil desde que você saiba o que ele conta e o que não conta.',
                    'body': '''
<h2>O que ele procura</h2>
<p>O painel pega os seus PA do turno e testa todas as combinações dos seus feitiços de dano, até oito lançamentos de profundidade, ficando com a que bate mais forte. É uma busca de verdade, não uma regra de bolso: ela descobre sem problemas que encadear três vezes um feitiço barato supera um lançamento do seu feitiço principal.</p>

<h2>Os PA de que ele parte</h2>
<p>Um personagem começa o turno com <strong>6 PA</strong>, 7 a partir do nível 100, e o seu equipamento se soma. O total é limitado a <strong>12</strong>: assim que o seu build chega lá, o painel não tem mais nada para gastar, não importa o que você empilhe. Se o seu combo precisa de um patamar, trave os PA em vez de ponderá-los, veja <a href="/guides/ap-mp-range-caps/">o guia dos limites</a>.</p>

<h2>Os limites que ele respeita</h2>
<p>Cada feitiço tem o seu custo e os seus limites, e a busca respeita todos: quantas vezes por turno, quantas sobre o mesmo alvo e se entra em recarga. Um feitiço limitado a dois lançamentos por turno nunca é contado três vezes, que é justamente o erro de uma conta de cabeça.</p>

<h2>O que ele não modela</h2>
<p>É um turno, contra um alvo, sem posicionamento, sem linha de visão e sem resistência do inimigo. Os bônus é você quem declara: marque os que realmente espera ter e o painel recalcula, para que um build que cresce depois de um primeiro feitiço de reforço mostre o total real. Leia o número como um teto para comparar dois builds, não como uma promessa sobre um combate.</p>

<p><em>Mude o equipamento e o turno muda com ele. <a href="/setup/">Calcule um build</a> e abra a página de feitiços para ver o seu.</em></p>
''',
                },
                'de': {
                    'title': 'Beste Runde: was die Schadenszahl wirklich zählt',
                    'desc': 'Die Zauberseite rechnet die stärkste Runde aus, die dein Build wirken kann. Das steckt in der Zahl, und das lässt sie bewusst weg.',
                    'lead': 'Auf der Zauberseite eines Builds sucht der Fashionista die stärkste Runde, die du wirken könntest, und zeigt die Summe. Eine nützliche Zahl, solange du weißt, was sie zählt und was nicht.',
                    'body': '''
<h2>Was sie sucht</h2>
<p>Das Panel nimmt deine AP für die Runde und probiert alle Kombinationen deiner Schadenszauber durch, bis zu acht Einsätze tief, und behält die stärkste. Das ist eine echte Suche, keine Faustregel: Sie findet ohne Weiteres, dass ein billiger Zauber dreimal gewirkt mehr bringt als ein einziger Einsatz deines Paradezaubers.</p>

<h2>Die AP, von denen sie ausgeht</h2>
<p>Eine Figur startet die Runde mit <strong>6 AP</strong>, ab Stufe 100 mit 7, deine Ausrüstung kommt dazu. Die Summe ist auf <strong>12</strong> gedeckelt: Sobald dein Build dort ist, hat das Panel nichts mehr zu verteilen, egal was du sonst stapelst. Braucht deine Kombo eine Schwelle, lege die AP fest, statt sie zu gewichten, siehe <a href="/guides/ap-mp-range-caps/">den Guide zu den Obergrenzen</a>.</p>

<h2>Die Grenzen, die sie einhält</h2>
<p>Jeder Zauber hat seine Kosten und seine eigenen Grenzen, und die Suche hält sie alle ein: wie oft pro Runde, wie oft auf dasselbe Ziel, und ob er auf Abklingzeit geht. Ein Zauber mit höchstens zwei Einsätzen pro Runde wird nie dreimal gezählt, und genau das ist der Fehler einer Kopfrechnung.</p>

<h2>Was sie nicht abbildet</h2>
<p>Es ist eine Runde, gegen ein Ziel, ohne Positionierung, ohne Sichtlinie und ohne gegnerische Resistenz. Die Boni meldest du an: Hake die an, die du wirklich erwartest, und das Panel rechnet neu, damit ein Build, der nach einem ersten Verstärkungszauber aufdreht, seine echte Summe zeigt. Nimm die Zahl als Obergrenze zum Vergleich zweier Builds, nicht als Versprechen für einen Kampf.</p>

<p><em>Ändere die Ausrüstung, und die Runde ändert sich mit. <a href="/setup/">Rechne einen Build</a> und öffne seine Zauberseite.</em></p>
''',
                },
            },
            'dofus2': {
                'en': {
                    'title': 'How Dofus 2 got its best-turn panel',
                    'desc': 'The best-turn damage panel now runs on Dofus 2, with Dofus 2 numbers rather than borrowed ones.',
                    'lead': 'This page used to explain why Dofus 2 had no best-turn total. It has one now, and the numbers behind it are its own.',
                    'body': '''
<h2>What changed</h2>
<p>To search a turn, the tool needs every spell at every rank: its AP cost, its damage rolls, how often it can be cast. That table was missing for Dofus 2, so the panel had nothing to search and stayed away. It is there now. A level 200 Iop has [[spells:Iop]] usable spells on Dofus 2 and [[spells:Iop:dofus3]] on Dofus 3, and not the same ones: across the eighteen classes both games share, [[differing-spell-names]] spell names differ. The panel orders them into the turn that hits hardest for the action points you have.</p>

<h2>Why it took so long</h2>
<p>We were reading a mirror of the game data, and that mirror publishes the Dofus 2 spells without their ranks. It was easy to conclude the game did not have them. Ankama publishes the table itself, and once we went to the source rather than the copy, every rank was there.</p>

<h2>Why we did not fake it in the meantime</h2>
<p>We could have copied the Dofus 3 numbers over and printed a total years ago. We did not: Dofus 2 is its own game, its spells were balanced separately, and a plausible number from the wrong version is worse than no number. What you read now is what the Dofus 2 client itself carries.</p>

<h2>How to use it</h2>
<p>Read the turn against the action points you actually expect to have, not the maximum. Lock your AP and MP to the breakpoints your combo needs and build around them, exactly as the <a href="/guides/ap-mp-range-caps/">caps guide</a> describes: a total that assumes an AP you never reach is a total for somebody else.</p>

<p><em>The panel now runs on every version the site covers. <a href="/guides/versions-explained/">Here is what separates them.</a></em></p>
''',
                },
                'fr': {
                    'title': 'Comment Dofus 2 a eu son panneau meilleur tour',
                    'desc': 'Le panneau du meilleur tour fonctionne maintenant sur Dofus 2, avec les chiffres de Dofus 2 et pas ceux du voisin.',
                    'lead': "Cette page expliquait pourquoi Dofus 2 n'avait pas de total de tour. Il en a un, et les chiffres derrière sont les siens.",
                    'body': '''
<h2>Ce qui a changé</h2>
<p>Pour chercher un tour, l'outil a besoin de chaque sort à chaque rang : son coût en PA, ses jets de dégâts, sa fréquence de lancer. Cette table manquait pour Dofus 2, donc le panneau n'avait rien à chercher et s'abstenait. Elle est là. Un Iop niveau 200 dispose de [[spells:Iop]] sorts utilisables sur Dofus 2 et [[spells:Iop:dofus3]] sur Dofus 3, et pas les mêmes : sur les dix-huit classes que les deux jeux partagent, [[differing-spell-names]] noms de sorts diffèrent. Le panneau les ordonne en le tour qui tape le plus fort pour les points d'action que tu as.</p>

<h2>Pourquoi ça a pris si longtemps</h2>
<p>Nous lisions un miroir des données du jeu, et ce miroir publie les sorts de Dofus 2 sans leurs rangs. Il était facile d'en conclure que le jeu ne les avait pas. Ankama publie la table lui-même, et le jour où nous sommes allés à la source plutôt qu'à la copie, tous les rangs y étaient.</p>

<h2>Pourquoi on n'a pas bricolé en attendant</h2>
<p>On aurait pu recopier les chiffres de Dofus 3 et afficher un total depuis des années. On ne l'a pas fait : Dofus 2 est un jeu à part, ses sorts ont été équilibrés séparément, et un chiffre crédible venu de la mauvaise version est pire que pas de chiffre. Ce que tu lis maintenant, c'est ce que porte le client Dofus 2 lui-même.</p>

<h2>Comment s'en servir</h2>
<p>Lis le tour avec les points d'action que tu auras vraiment, pas avec le maximum. Verrouille tes PA et tes PM aux paliers dont ton combo a besoin et construis autour, exactement comme le décrit <a href="/guides/ap-mp-range-caps/">le guide des plafonds</a> : un total qui suppose un PA que tu n'atteins jamais est un total pour quelqu'un d'autre.</p>

<p><em>Le panneau tourne maintenant sur toutes les versions couvertes par le site. <a href="/guides/versions-explained/">Voici ce qui les sépare.</a></em></p>
''',
                },
                'es': {
                    'title': 'Cómo Dofus 2 consiguió su panel de mejor turno',
                    'desc': 'El panel de daño del mejor turno ya funciona en Dofus 2, con cifras propias de Dofus 2 y no prestadas.',
                    'lead': 'Esta página explicaba por qué Dofus 2 no tenía total de turno. Ya lo tiene, y las cifras que hay detrás son suyas.',
                    'body': '''
<h2>Qué ha cambiado</h2>
<p>Para buscar un turno, la herramienta necesita cada hechizo en cada rango: su coste en PA, sus tiradas de daño y cuántas veces puede lanzarse. Esa tabla faltaba en Dofus 2, así que el panel no tenía nada que buscar y se mantenía al margen. Ya está. Un Yopuka de nivel 200 tiene [[spells:Iop]] hechizos utilizables en Dofus 2 y [[spells:Iop:dofus3]] en Dofus 3, y no los mismos: en las dieciocho clases que ambos juegos comparten, [[differing-spell-names]] nombres de hechizo difieren. El panel los ordena en el turno que más pega con los puntos de acción que tengas.</p>

<h2>Por qué ha tardado tanto</h2>
<p>Leíamos un espejo de los datos del juego, y ese espejo publica los hechizos de Dofus 2 sin sus rangos. Era fácil concluir que el juego no los tenía. Ankama publica la tabla por su cuenta, y en cuanto fuimos a la fuente en lugar de a la copia, todos los rangos estaban ahí.</p>

<h2>Por qué no lo falseamos mientras tanto</h2>
<p>Podríamos haber copiado las cifras de Dofus 3 y mostrar un total hace años. No lo hicimos: Dofus 2 es un juego aparte, sus hechizos se equilibraron por separado, y una cifra creíble venida de la versión equivocada es peor que ninguna cifra. Lo que lees ahora es lo que lleva el propio cliente de Dofus 2.</p>

<h2>Cómo usarlo</h2>
<p>Lee el turno con los puntos de acción que vayas a tener de verdad, no con el máximo. Bloquea tus PA y PM en los umbrales que tu combo necesita y construye alrededor, tal y como explica la <a href="/guides/ap-mp-range-caps/">guía de topes</a>: un total que da por hecho un PA que nunca alcanzas es un total para otra persona.</p>

<p><em>El panel funciona ya en todas las versiones que cubre el sitio. <a href="/guides/versions-explained/">Esto es lo que las diferencia.</a></em></p>
''',
                },
                'pt': {
                    'title': 'Como o Dofus 2 ganhou o painel de melhor turno',
                    'desc': 'O painel de dano do melhor turno já funciona no Dofus 2, com números do próprio Dofus 2 e não emprestados.',
                    'lead': 'Esta página explicava por que o Dofus 2 não tinha total de turno. Agora tem, e os números por trás dele são os seus.',
                    'body': '''
<h2>O que mudou</h2>
<p>Para procurar um turno, a ferramenta precisa de cada feitiço em cada patamar: o custo em PA, as rolagens de dano e quantas vezes pode ser lançado. Essa tabela faltava no Dofus 2, então o painel não tinha o que procurar e ficava de fora. Agora está lá. Um Iop de nível 200 tem [[spells:Iop]] feitiços utilizáveis no Dofus 2 e [[spells:Iop:dofus3]] no Dofus 3, e não os mesmos: nas dezoito classes que os dois jogos partilham, [[differing-spell-names]] nomes de feitiço diferem. O painel os organiza no turno que bate mais forte com os pontos de ação que você tem.</p>

<h2>Por que demorou tanto</h2>
<p>Líamos um espelho dos dados do jogo, e esse espelho publica os feitiços do Dofus 2 sem os patamares. Era fácil concluir que o jogo não os tinha. A Ankama publica a tabela por conta própria, e assim que fomos à fonte em vez da cópia, todos os patamares estavam lá.</p>

<h2>Por que não inventamos nada nesse meio-tempo</h2>
<p>Poderíamos ter copiado os números do Dofus 3 e mostrado um total há anos. Não fizemos: o Dofus 2 é um jogo à parte, seus feitiços foram equilibrados separadamente, e um número convincente vindo da versão errada é pior do que número nenhum. O que você lê agora é o que o próprio cliente do Dofus 2 carrega.</p>

<h2>Como usar</h2>
<p>Leia o turno com os pontos de ação que você realmente terá, não com o máximo. Trave seus PA e PM nos patamares de que o seu combo precisa e monte em volta deles, exatamente como descreve o <a href="/guides/ap-mp-range-caps/">guia dos limites</a>: um total que pressupõe um PA que você nunca alcança é um total para outra pessoa.</p>

<p><em>O painel agora funciona em todas as versões que o site cobre. <a href="/guides/versions-explained/">Veja o que as separa.</a></em></p>
''',
                },
                'de': {
                    'title': 'Wie Dofus 2 sein Panel „Beste Runde“ bekam',
                    'desc': 'Das Schadenspanel für die beste Runde läuft jetzt auch auf Dofus 2, mit eigenen Zahlen statt geliehenen.',
                    'lead': 'Diese Seite erklärte, warum Dofus 2 keine Rundensumme hatte. Es hat jetzt eine, und die Zahlen dahinter sind seine eigenen.',
                    'body': '''
<h2>Was sich geändert hat</h2>
<p>Um eine Runde zu suchen, braucht das Werkzeug jeden Zauber auf jeder Stufe: seine AP-Kosten, seine Schadenswürfe und wie oft er gewirkt werden darf. Diese Tabelle fehlte für Dofus 2, also hatte das Panel nichts zu durchsuchen und blieb weg. Jetzt ist sie da. Ein Iop auf Stufe 200 hat in Dofus 2 [[spells:Iop]] nutzbare Zauber und in Dofus 3 [[spells:Iop:dofus3]], aber nicht dieselben: in den achtzehn Klassen, die beide Spiele teilen, unterscheiden sich [[differing-spell-names]] Zaubernamen. Das Panel ordnet sie zu der Runde, die mit deinen Aktionspunkten am härtesten trifft.</p>

<h2>Warum es so lange gedauert hat</h2>
<p>Wir lasen einen Spiegel der Spieldaten, und dieser Spiegel veröffentlicht die Zauber von Dofus 2 ohne ihre Stufen. Daraus ließ sich leicht schließen, das Spiel habe sie nicht. Ankama veröffentlicht die Tabelle selbst, und sobald wir zur Quelle statt zur Kopie gegangen sind, war jede Stufe da.</p>

<h2>Warum wir in der Zwischenzeit nichts erfunden haben</h2>
<p>Wir hätten die Zahlen von Dofus 3 übernehmen und seit Jahren eine Summe anzeigen können. Haben wir nicht: Dofus 2 ist ein eigenes Spiel, seine Zauber wurden getrennt ausbalanciert, und eine glaubwürdige Zahl aus der falschen Version ist schlimmer als gar keine. Was du jetzt liest, trägt der Dofus-2-Client selbst.</p>

<h2>So nutzt du es</h2>
<p>Lies die Runde mit den Aktionspunkten, die du wirklich haben wirst, nicht mit dem Maximum. Sperre deine AP und BP auf die Schwellen, die deine Kombo braucht, und baue darum herum, genau wie es der <a href="/guides/ap-mp-range-caps/">Guide zu den Obergrenzen</a> beschreibt: eine Summe, die einen AP voraussetzt, den du nie erreichst, ist eine Summe für jemand anderen.</p>

<p><em>Das Panel läuft jetzt auf jeder Version, die die Seite abdeckt. <a href="/guides/versions-explained/">Das unterscheidet sie.</a></em></p>
''',
                },
            },
            'retro': {
                'en': {
                    'title': 'Best turn on Dofus Retro: no AP cap, and a smaller spell book',
                    'desc': 'Retro reads the best-turn panel differently: 1.29 never got the AP limitation, so a turn is not stopped at 12 AP.',
                    'lead': 'The best-turn panel runs on Dofus Retro, but two things about 1.29 change how you read it: there is no AP cap, and the spell book is much smaller.',
                    'body': '''
<h2>No cap on the turn</h2>
<p>A Retro character starts at <strong>6 AP</strong>, 7 from level 100, like everyone else, and gear adds on top. The difference is that 1.29 never got the AP, MP and range limitation the modern game introduced, so nothing stops the total at 12. Stack +10 AP from level 100 and the panel really does search a 17 AP turn.</p>

<h2>A smaller spell book</h2>
<p>Retro classes carry far fewer damage spells than modern ones: a level 200 Iop reads [[spells:Iop]] usable spells here against [[spells:Iop:dofus3]] on Dofus 3. Fewer options make the search shorter and the answer blunter, and they make AP breakpoints matter more, since there is less to fill a turn with.</p>

<h2>What that means when you gear</h2>
<p>Because AP is uncapped, AP keeps paying on Retro long after it would be wasted elsewhere. That is worth remembering when you weight your stats: the modern habit of stopping at 12 AP comes from a rule 1.29 does not have.</p>

<p><em>Set your weights, solve, and open the spells page. <a href="/setup/">Start a Retro build here.</a></em></p>
''',
                },
                'fr': {
                    'title': 'Meilleur tour Dofus Retro : PA sans plafond, moins de sorts',
                    'desc': "Retro lit le panneau du meilleur tour autrement : la 1.29 n'a jamais eu la limitation PA, donc le tour ne s'arrête pas à 12 PA.",
                    'lead': "Le panneau du meilleur tour tourne sur Dofus Retro, mais deux choses propres à la 1.29 changent la lecture : il n'y a pas de plafond de PA, et le livre de sorts est bien plus court.",
                    'body': '''
<h2>Pas de plafond sur le tour</h2>
<p>Un personnage Retro démarre à <strong>6 PA</strong>, 7 à partir du niveau 100, comme tout le monde, et le stuff s'ajoute. La différence, c'est que la 1.29 n'a jamais reçu la limitation PA, PM et portée introduite par le jeu moderne : rien n'arrête donc le total à 12. Empile +10 PA à partir du niveau 100 et le panneau cherche vraiment un tour à 17 PA.</p>

<h2>Un livre de sorts plus court</h2>
<p>Les classes Retro ont bien moins de sorts de dégâts que les modernes : un Iop niveau 200 lit [[spells:Iop]] sorts utilisables ici, contre [[spells:Iop:dofus3]] sur Dofus 3. Moins d'options, donc une recherche plus courte et une réponse plus tranchée, et des paliers de PA qui comptent davantage puisqu'il y a moins de quoi remplir un tour.</p>

<h2>Ce que ça change quand tu t'équipes</h2>
<p>Comme les PA ne sont pas plafonnés, ils continuent de payer sur Retro bien après le point où ils seraient gaspillés ailleurs. Bon à garder en tête au moment de pondérer : le réflexe moderne de s'arrêter à 12 PA vient d'une règle que la 1.29 n'a pas.</p>

<p><em>Pose tes poids, calcule, et ouvre la page des sorts. <a href="/setup/">Commence un build Retro ici.</a></em></p>
''',
                },
                'es': {
                    'title': 'Mejor turno en Dofus Retro: sin límite de PA y menos hechizos',
                    'desc': 'Retro lee el panel del mejor turno de otra forma: la 1.29 nunca tuvo la limitación de PA, así que el turno no se para en 12 PA.',
                    'lead': 'El panel del mejor turno funciona en Dofus Retro, pero dos cosas propias de la 1.29 cambian cómo se lee: no hay límite de PA y el libro de hechizos es mucho más corto.',
                    'body': '''
<h2>Sin límite en el turno</h2>
<p>Un personaje de Retro empieza con <strong>6 PA</strong>, 7 a partir del nivel 100, como todos, y el equipo se suma. La diferencia es que la 1.29 nunca recibió la limitación de PA, PM y alcance que introdujo el juego moderno, así que nada detiene el total en 12. Apila +10 PA a partir del nivel 100 y el panel busca de verdad un turno de 17 PA.</p>

<h2>Un libro de hechizos más corto</h2>
<p>Las clases de Retro tienen muchos menos hechizos de daño que las modernas: un Yopuka de nivel 200 dispone aquí de [[spells:Iop]] hechizos utilizables, frente a [[spells:Iop:dofus3]] en Dofus 3. Menos opciones significan una búsqueda más corta y una respuesta más tajante, y hacen que los umbrales de PA pesen más, porque hay menos con que llenar un turno.</p>

<h2>Qué cambia al equiparte</h2>
<p>Como los PA no están limitados, siguen rindiendo en Retro mucho después del punto en que se desperdiciarían en otras versiones. Conviene recordarlo al ponderar: la costumbre moderna de parar en 12 PA viene de una regla que la 1.29 no tiene.</p>

<p><em>Pon tus pesos, calcula y abre la página de hechizos. <a href="/setup/">Empieza aquí un build de Retro.</a></em></p>
''',
                },
                'pt': {
                    'title': 'Melhor turno no Dofus Retro: sem limite de PA e menos feitiços',
                    'desc': 'O Retro lê o painel do melhor turno de outra forma: o 1.29 nunca teve a limitação de PA, então o turno não para nos 12 PA.',
                    'lead': 'O painel do melhor turno funciona no Dofus Retro, mas duas coisas próprias do 1.29 mudam a leitura: não há limite de PA e o livro de feitiços é bem mais curto.',
                    'body': '''
<h2>Sem limite no turno</h2>
<p>Um personagem de Retro começa com <strong>6 PA</strong>, 7 a partir do nível 100, como todo mundo, e o equipamento se soma. A diferença é que o 1.29 nunca recebeu a limitação de PA, PM e alcance que o jogo moderno introduziu, então nada trava o total nos 12. Empilhe +10 PA a partir do nível 100 e o painel procura mesmo um turno de 17 PA.</p>

<h2>Um livro de feitiços mais curto</h2>
<p>As classes do Retro têm muito menos feitiços de dano do que as modernas: um Iop de nível 200 lê aqui [[spells:Iop]] feitiços utilizáveis, contra [[spells:Iop:dofus3]] no Dofus 3. Menos opções dão uma busca mais curta e uma resposta mais seca, e fazem os patamares de PA contarem mais, porque há menos com que encher um turno.</p>

<h2>O que muda quando você se equipa</h2>
<p>Como os PA não têm limite, eles continuam rendendo no Retro muito depois do ponto em que seriam desperdiçados em outras versões. Vale a pena lembrar ao ponderar: o hábito moderno de parar nos 12 PA vem de uma regra que o 1.29 não tem.</p>

<p><em>Defina os seus pesos, calcule e abra a página de feitiços. <a href="/setup/">Comece aqui um build de Retro.</a></em></p>
''',
                },
                'de': {
                    'title': 'Beste Runde auf Dofus Retro: keine AP-Grenze, weniger Zauber',
                    'desc': 'Retro liest das Panel „Beste Runde“ anders: 1.29 bekam nie die AP-Begrenzung, die Runde endet also nicht bei 12 AP.',
                    'lead': 'Das Panel „Beste Runde“ läuft auf Dofus Retro, aber zwei Eigenheiten von 1.29 ändern die Lesart: Es gibt keine AP-Obergrenze, und das Zauberbuch ist deutlich kürzer.',
                    'body': '''
<h2>Keine Grenze für die Runde</h2>
<p>Eine Retro-Figur startet mit <strong>6 AP</strong>, ab Stufe 100 mit 7, wie alle anderen, die Ausrüstung kommt dazu. Der Unterschied: 1.29 erhielt nie die Begrenzung von AP, BP und Reichweite, die das moderne Spiel eingeführt hat, also stoppt nichts die Summe bei 12. Stapel ab Stufe 100 +10 AP, und das Panel durchsucht wirklich eine Runde mit 17 AP.</p>

<h2>Ein kürzeres Zauberbuch</h2>
<p>Retro-Klassen haben weit weniger Schadenszauber als moderne: Ein Iop auf Stufe 200 liest hier [[spells:Iop]] nutzbare Zauber, gegenüber [[spells:Iop:dofus3]] auf Dofus 3. Weniger Optionen bedeuten eine kürzere Suche und eine schroffere Antwort, und sie machen AP-Schwellen wichtiger, weil weniger da ist, um eine Runde zu füllen.</p>

<h2>Was das beim Ausrüsten bedeutet</h2>
<p>Weil AP nicht gedeckelt sind, zahlen sie sich auf Retro noch lange aus, wo sie anderswo längst verschwendet wären. Das lohnt sich beim Gewichten zu merken: Die moderne Gewohnheit, bei 12 AP aufzuhören, stammt aus einer Regel, die 1.29 nicht kennt.</p>

<p><em>Gewichte setzen, rechnen, Zauberseite öffnen. <a href="/setup/">Starte hier einen Retro-Build.</a></em></p>
''',
                },
            },
        },
    },

    # ------------------------------------------------------------------ #
    'inventory-and-your-own-rolls': {
        'published': '2026-08-12',
        'i18n': {
            'en': {
                'title': 'Build from what you own: the inventory and your own rolls',
                'desc': 'Save the items you actually have, with the rolls you actually got, and the optimizer will judge your gear instead of an average item.',
                'lead': 'By default the tool picks from the whole encyclopedia, using each item as the game describes it. If you tell it what you own, it stops guessing and starts working with your real gear.',
                'body': '''
<h2>What the inventory is</h2>
<p>The inventory is a list of the items you actually have, kept per account and sorted into folders. A folder can be a character, a set you are farming, or a stash you are willing to sell. For each item you can save the <strong>rolls you got</strong>, not the average the encyclopedia shows.</p>

<h2>Why the rolls matter</h2>
<p>Every Dofus item rolls inside a range, so the encyclopedia number is a description, not your item. A hat listed at 41 to 50 Intelligence might be a 43 in your bag. Feed that in and the optimizer stops crediting your gear with points it does not have, which is the single most common reason a solved build looks better on screen than in game.</p>

<h2>The three modes</h2>
<p>Each build chooses how to use the inventory, in the options:</p>
<ul>
<li><strong>Only encyclopedia items</strong>: the inventory is ignored. Good for planning a build you have not farmed yet.</li>
<li><strong>Encyclopedia items + my inventory</strong>: the whole catalogue stays available, but any item you own is judged on your saved rolls. This is the honest middle: it can still suggest something you do not have, and it will not lie about what you do.</li>
<li><strong>Only items from my inventory</strong>: the pool shrinks to that folder. This answers a different question, which is the best build you can equip <em>tonight</em>, with no shopping.</li>
</ul>

<h2>Two details worth knowing</h2>
<p>An item you locked stays allowed even in the restricted mode, so a piece you are set on is never dropped just because you have not entered it. If you have several copies, the rolls come from the last one you added with saved rolls.</p>

<h2>What it cannot do</h2>
<p>It only knows what you type in. There is no game connection and no import, so an inventory is worth exactly the care you put into it. The upside is that the solution you get back is displayed with the same rolls it was optimized with, so what you read is what the solver actually used.</p>

<p><em>Start a folder on the <a href="/inventory/">inventory page</a>, then pick a mode in your build options. New here? <a href="/setup/">Solve a build first.</a></em></p>
''',
            },
            'fr': {
                'title': "Build avec ce que tu possèdes : l'inventaire et tes vrais jets",
                'desc': "Enregistre les objets que tu as vraiment, avec les jets que tu as vraiment eus, et l'optimiseur jugera ton stuff au lieu d'un objet moyen.",
                'lead': "Par défaut, l'outil pioche dans toute l'encyclopédie et prend chaque objet tel que le jeu le décrit. Si tu lui dis ce que tu possèdes, il arrête de supposer et travaille avec ton vrai stuff.",
                'body': '''
<h2>Ce qu'est l'inventaire</h2>
<p>L'inventaire, c'est la liste des objets que tu as réellement, rangée par dossiers et gardée sur ton compte. Un dossier peut être un personnage, une panoplie que tu farmes, ou un stock que tu comptes revendre. Pour chaque objet, tu peux enregistrer <strong>les jets que tu as obtenus</strong>, pas la moyenne affichée par l'encyclopédie.</p>

<h2>Pourquoi les jets comptent</h2>
<p>Chaque objet Dofus tire dans une fourchette : le chiffre de l'encyclopédie est une description, pas ton objet. Une coiffe annoncée entre 41 et 50 Intelligence peut très bien être un 43 dans ton sac. Renseigne-le et l'optimiseur arrête de créditer ton stuff de points qu'il n'a pas, ce qui est la raison numéro un pour laquelle un build calculé a plus fière allure à l'écran qu'en jeu.</p>

<h2>Les trois modes</h2>
<p>Chaque build choisit comment se servir de l'inventaire, dans les options :</p>
<ul>
<li><strong>Uniquement les objets de l'encyclopédie</strong> : l'inventaire est ignoré. Parfait pour préparer un build que tu n'as pas encore farmé.</li>
<li><strong>Les objets de l'encyclopédie + mon inventaire</strong> : tout le catalogue reste disponible, mais un objet que tu possèdes est jugé sur tes jets. C'est le juste milieu honnête : il peut encore te proposer ce que tu n'as pas, et il ne mentira pas sur ce que tu as.</li>
<li><strong>Uniquement les objets de mon inventaire</strong> : le pool se réduit à ce dossier. Ça répond à une autre question : le meilleur build que tu peux équiper <em>ce soir</em>, sans rien acheter.</li>
</ul>

<h2>Deux détails à connaître</h2>
<p>Un objet que tu as verrouillé reste autorisé même en mode restreint : une pièce sur laquelle tu es décidé n'est jamais écartée parce que tu ne l'as pas saisie. Si tu as plusieurs exemplaires, on prend les jets du dernier que tu as ajouté avec des jets enregistrés.</p>

<h2>Ce qu'il ne sait pas faire</h2>
<p>Il ne connaît que ce que tu tapes. Il n'y a aucune connexion au jeu et aucun import : un inventaire vaut exactement le soin que tu y mets. En échange, la solution qu'on te rend est affichée avec les jets qui ont servi à l'optimiser, donc ce que tu lis est bien ce que le solveur a utilisé.</p>

<p><em>Crée un dossier sur la <a href="/inventory/">page inventaire</a>, puis choisis un mode dans les options de ton build. Tu débutes ? <a href="/setup/">Calcule d'abord un build.</a></em></p>
''',
            },
            'es': {
                'title': 'Construye con lo que tienes: el inventario y tus propias tiradas',
                'desc': 'Guarda los objetos que tienes de verdad, con las tiradas que te salieron, y el optimizador juzgará tu equipo en vez de un objeto medio.',
                'lead': 'Por defecto la herramienta elige de toda la enciclopedia y toma cada objeto tal como lo describe el juego. Si le dices lo que tienes, deja de suponer y trabaja con tu equipo real.',
                'body': '''
<h2>Qué es el inventario</h2>
<p>El inventario es la lista de los objetos que tienes realmente, ordenada en carpetas y guardada en tu cuenta. Una carpeta puede ser un personaje, un set que estás farmeando o un alijo que piensas vender. De cada objeto puedes guardar <strong>las tiradas que te salieron</strong>, no la media que muestra la enciclopedia.</p>

<h2>Por qué importan las tiradas</h2>
<p>Cada objeto de Dofus tira dentro de un rango: la cifra de la enciclopedia es una descripción, no tu objeto. Un sombrero anunciado entre 41 y 50 de Inteligencia puede ser un 43 en tu bolsa. Introdúcelo y el optimizador dejará de acreditar a tu equipo puntos que no tiene, que es la razón número uno de que un build calculado luzca mejor en pantalla que en juego.</p>

<h2>Los tres modos</h2>
<p>Cada build elige cómo usar el inventario, en las opciones:</p>
<ul>
<li><strong>Solo objetos de la enciclopedia</strong>: el inventario se ignora. Ideal para preparar un build que aún no has farmeado.</li>
<li><strong>Objetos de la enciclopedia + mi inventario</strong>: sigue disponible todo el catálogo, pero un objeto que posees se juzga por tus tiradas. Es el término medio honesto: aún puede proponerte lo que no tienes, y no mentirá sobre lo que sí.</li>
<li><strong>Solo objetos de mi inventario</strong>: el conjunto se reduce a esa carpeta. Responde a otra pregunta: el mejor build que puedes equipar <em>esta noche</em>, sin comprar nada.</li>
</ul>

<h2>Dos detalles que conviene saber</h2>
<p>Un objeto que has asegurado sigue permitido incluso en el modo restringido: una pieza que tienes decidida nunca se descarta por no haberla introducido. Si tienes varias copias con tiradas guardadas, se usan las tiradas de la última que añadiste.</p>

<h2>Qué no puede hacer</h2>
<p>Solo sabe lo que escribes. No hay conexión con el juego ni importación: un inventario vale exactamente el cuidado que le pongas. A cambio, la solución que recibes se muestra con las mismas tiradas con las que se optimizó, así que lo que lees es lo que el solver usó.</p>

<p><em>Crea una carpeta en la <a href="/inventory/">página de inventario</a> y luego elige un modo en las opciones del build. ¿Empiezas ahora? <a href="/setup/">Calcula antes un build.</a></em></p>
''',
            },
            'pt': {
                'title': 'Monte com o que você tem: o inventário e os seus próprios valores',
                'desc': 'Guarde os itens que você tem de verdade, com os valores que saíram para você, e o otimizador julga o seu equipamento em vez de um item médio.',
                'lead': 'Por padrão a ferramenta escolhe em toda a enciclopédia e usa cada item tal como o jogo o descreve. Se você disser o que tem, ela deixa de adivinhar e trabalha com o seu equipamento real.',
                'body': '''
<h2>O que é o inventário</h2>
<p>O inventário é a lista dos itens que você tem de verdade, arrumada em pastas e guardada na sua conta. Uma pasta pode ser um personagem, um conjunto que você está farmando ou um lote que pretende vender. De cada item você pode guardar <strong>os valores que saíram para você</strong>, e não a média que a enciclopédia mostra.</p>

<h2>Por que os valores contam</h2>
<p>Cada item de Dofus sai dentro de um intervalo: o número da enciclopédia é uma descrição, não o seu item. Um chapéu anunciado entre 41 e 50 de Inteligência pode ser um 43 na sua mochila. Coloque isso lá e o otimizador deixa de creditar ao seu equipamento pontos que ele não tem, que é a razão número um para um build calculado parecer melhor na tela do que no jogo.</p>

<h2>Os três modos</h2>
<p>Cada build escolhe como usar o inventário, nas opções:</p>
<ul>
<li><strong>Apenas itens da enciclopédia</strong>: o inventário é ignorado. Bom para preparar um build que você ainda não farmou.</li>
<li><strong>Itens da enciclopédia + meu inventário</strong>: todo o catálogo continua disponível, mas um item que você tem é julgado pelos seus valores. É o meio-termo honesto: ele ainda pode propor o que você não tem, e não mente sobre o que você tem.</li>
<li><strong>Apenas itens do meu inventário</strong>: a seleção encolhe para essa pasta. Responde a outra pergunta: o melhor build que você consegue equipar <em>hoje à noite</em>, sem comprar nada.</li>
</ul>

<h2>Dois detalhes a saber</h2>
<p>Um item que você travou continua permitido mesmo no modo restrito: uma peça que você já decidiu nunca é posta de lado só porque não foi cadastrada. Se você tem várias cópias com valores salvos, valem os valores da última que você adicionou.</p>

<h2>O que ele não consegue fazer</h2>
<p>Ele só sabe o que você escreve. Não há ligação com o jogo nem importação: um inventário vale exatamente o cuidado que você der a ele. Em troca, a solução que você recebe é mostrada com os mesmos valores com que foi otimizada, então o que você lê é o que o solver usou.</p>

<p><em>Crie uma pasta na <a href="/inventory/">página do inventário</a> e escolha depois um modo nas opções do build. Está começando? <a href="/setup/">Calcule primeiro um build.</a></em></p>
''',
            },
            'de': {
                'title': 'Bau mit dem, was du hast: das Inventar und deine echten Werte',
                'desc': 'Trag die Items ein, die du wirklich hast, mit den Werten, die du gewürfelt hast, und der Optimierer bewertet deine Ausrüstung statt eines Durchschnittsitems.',
                'lead': 'Standardmäßig wählt das Werkzeug aus der ganzen Enzyklopädie und nimmt jedes Item so, wie das Spiel es beschreibt. Sagst du ihm, was du besitzt, hört es auf zu raten und rechnet mit deiner echten Ausrüstung.',
                'body': '''
<h2>Was das Inventar ist</h2>
<p>Das Inventar ist die Liste der Items, die du tatsächlich hast, in Ordnern sortiert und an deinem Konto gespeichert. Ein Ordner kann eine Figur sein, ein Set, das du gerade farmst, oder ein Lager, das du verkaufen willst. Zu jedem Item kannst du <strong>die Werte speichern, die du gewürfelt hast</strong>, nicht den Durchschnitt aus der Enzyklopädie.</p>

<h2>Warum die Würfe zählen</h2>
<p>Jedes Dofus-Item würfelt in einer Spanne: Die Zahl in der Enzyklopädie ist eine Beschreibung, nicht dein Item. Ein Hut mit 41 bis 50 Intelligenz kann in deiner Tasche eine 43 sein. Trag das ein, und der Optimierer schreibt deiner Ausrüstung keine Punkte mehr gut, die sie nicht hat. Genau daran liegt es meistens, wenn ein gerechneter Build am Bildschirm besser aussieht als im Spiel.</p>

<h2>Die drei Modi</h2>
<p>Jeder Build entscheidet in den Optionen, wie es das Inventar nutzt:</p>
<ul>
<li><strong>Nur Enzyklopädie-Gegenstände</strong>: Das Inventar wird ignoriert. Gut, um einen Build zu planen, den du noch nicht gefarmt hast.</li>
<li><strong>Enzyklopädie-Gegenstände + mein Inventar</strong>: Der ganze Katalog bleibt verfügbar, aber ein Item, das du besitzt, wird mit deinen Werten bewertet. Das ist die ehrliche Mitte: Es darf dir weiter vorschlagen, was du nicht hast, und lügt nicht über das, was du hast.</li>
<li><strong>Nur Gegenstände aus meinem Inventar</strong>: Die Auswahl schrumpft auf diesen Ordner. Das beantwortet eine andere Frage, nämlich den besten Build, den du <em>heute Abend</em> anlegen kannst, ohne einzukaufen.</li>
</ul>

<h2>Zwei Details, die man kennen sollte</h2>
<p>Ein Item, das du festgelegt hast, bleibt auch im eingeschränkten Modus erlaubt: Ein Teil, auf das du dich festgelegt hast, fliegt nie raus, nur weil du es nicht eingetragen hast. Hast du mehrere Exemplare mit gespeicherten Werten, zählen die Werte des zuletzt hinzugefügten.</p>

<h2>Was es nicht kann</h2>
<p>Es kennt nur, was du einträgst. Es gibt keine Verbindung zum Spiel und keinen Import: Ein Inventar ist genau so viel wert wie die Sorgfalt, die du hineinsteckst. Dafür wird die Lösung mit denselben Werten angezeigt, mit denen sie optimiert wurde, du liest also genau das, womit der Solver gerechnet hat.</p>

<p><em>Leg einen Ordner auf der <a href="/inventory/">Inventarseite</a> an und wähl dann einen Modus in den Build-Optionen. Neu hier? <a href="/setup/">Rechne zuerst einen Build.</a></em></p>
''',
            },
        },
    },

    # ------------------------------------------------------------------ #
    # Touch and Retro fed pets are their own items; Dragoturkeys share their slot
    'pets-mounts-and-shields': {
        'published': '2026-08-16',
        'version_groups': {'touch': 'touch', 'retro': 'retro'},
        'i18n_by_group': {
            'modern': {
                'en': {
                    'title': 'Pets, mounts and shields: the slots people leave empty',
                    'desc': "The pet slot and the shield slot are free stats most builds waste. What each one gives in modern Dofus, and how to tell the optimizer what you own.",
                    'lead': "Two slots decide more than players think, and both are usually left to whatever was lying around. Here is what the pet slot and the shield slot are worth.",
                    'body': '''
<h2>Three things, two slots</h2>
<p>A pet, a mount and a shield are not decoration. The pet slot holds either a pet or a mount, never both, and the shield slot holds a shield. Between them they carry as much as a good ring, and they are the two slots people fill last, with whatever they happened to have. An optimizer notices immediately: give it the whole roster and it will often hand you a build you did not expect.</p>

<h2>Pets carry their bonus in the game's own data</h2>
<p>In Dofus 3, the beta and Dofus 2, each pet's bonus is written in the game data, so the Fashionista reads it directly: a Bow Meow shows its Power and Dodge, a Bow Wow its Wisdom, and the optimizer treats them like any other item. The catch is on your side, not the tool's: a pet only gives those numbers while it is looked after. The build assumes a pet in good shape.</p>

<h2>Mounts share the pet slot</h2>
<p>A mount is not a separate slot: it goes where the pet goes, so every mount you consider is a pet you give up. On Dofus 3, the beta and Dofus 2, most of the pet-slot roster is mounts, and their stats can be significant, which is exactly why the choice deserves a moment rather than a habit.</p>
<p>You almost certainly do not own all of them, so on Dofus 3, the beta and Dofus 2 the Fashionista lets you switch off the families you cannot ride: Dragoturkeys, Seemyools and Rhineetles each have their own toggle in the build options. Turn off what you do not have and the solution becomes something you can actually equip today.</p>

<h2>Shields are a real slot</h2>
<p>Shields are ordinary equipment here: they carry resistance, sometimes vitality or damage, and the optimizer weighs them against everything else. There is a single switch to include or exclude them, which is useful when you are building for a mode where you would rather not spend the slot.</p>

<h2>Getting it right in the tool</h2>
<p>Start by telling the truth about what you own: switch off the mount families you do not have, and decide whether shields are in. Then let the optimizer choose. If a pet or a mount surprises you, open its page and read what it actually gives before you dismiss it.</p>

<p><em>Not sure what your pet slot is worth? <a href="/setup/">Let the optimizer decide.</a></em></p>
''',
                },
                'fr': {
                    'title': "Familiers, montures et boucliers : les emplacements qu'on laisse vides",
                    'desc': "L'emplacement familier et le bouclier sont des stats gratuites que la plupart des builds gaspillent. Ce qu'ils valent, et comment les régler.",
                    'lead': "Deux emplacements pèsent plus lourd qu'on ne croit, et les deux sont bouclés avec ce qui traînait. Voilà ce que valent vraiment le familier et le bouclier.",
                    'body': '''
<h2>Trois objets, deux emplacements</h2>
<p>Un familier, une monture et un bouclier, ce n'est pas de la décoration. L'emplacement familier accueille soit un familier soit une monture, jamais les deux, et l'emplacement bouclier accueille un bouclier. À eux deux, ils portent autant qu'un bon anneau, et ce sont les deux emplacements qu'on remplit en dernier, avec ce qu'on avait sous la main. Un optimiseur, lui, le voit tout de suite : donne-lui la liste complète et il te sortira souvent un build auquel tu ne pensais pas.</p>

<h2>Les familiers portent leur bonus dans les données du jeu</h2>
<p>Sur Dofus 3, la beta et Dofus 2, le bonus de chaque familier est écrit dans les données du jeu : Dofus Fashionista le lit directement. Un Chacha affiche sa Puissance et sa Fuite, un Chienchien sa Sagesse, et l'optimiseur les traite comme n'importe quel autre objet. Le piège est de ton côté, pas du sien : un familier ne donne ces chiffres que s'il est entretenu. Le build suppose un familier en forme.</p>

<h2>La monture prend la place du familier</h2>
<p>Une monture n'est pas un emplacement à part : elle va là où va le familier, donc chaque monture envisagée est un familier auquel tu renonces. Sur Dofus 3, la bêta et Dofus 2, la majorité des objets de cet emplacement sont des montures, et leurs stats ne sont pas anecdotiques : la question mérite une minute de réflexion plutôt qu'une habitude.</p>
<p>Tu ne les possèdes sûrement pas toutes, alors sur Dofus 3, la bêta et Dofus 2, Dofus Fashionista te laisse couper les familles que tu ne peux pas monter : Dragodindes, Muldos et Volkornes ont chacun leur case dans les options du build. Décoche ce que tu n'as pas, et la solution devient quelque chose que tu peux réellement équiper aujourd'hui.</p>

<h2>Le bouclier est un vrai emplacement</h2>
<p>Ici, les boucliers sont de l'équipement comme un autre : ils apportent de la résistance, parfois de la vitalité ou des dommages, et l'optimiseur les met en concurrence avec le reste. Une seule case les inclut ou les exclut, ce qui est pratique quand tu prépares un mode où tu préfères garder l'emplacement libre.</p>

<h2>Le régler correctement dans l'outil</h2>
<p>Commence par dire la vérité sur ce que tu possèdes : coupe les familles de montures que tu n'as pas, et tranche sur les boucliers. Ensuite, laisse l'optimiseur choisir. Si un familier ou une monture te surprend, ouvre sa page et lis ce qu'il donne vraiment avant de l'écarter.</p>

<p><em>Tu ne sais pas ce que vaut ton emplacement familier ? <a href="/setup/">Laisse l'optimiseur trancher.</a></em></p>
''',
                },
                'es': {
                    'title': 'Mascotas, monturas y escudos: las ranuras que se dejan vacías',
                    'desc': 'La ranura de mascota y la de escudo son características gratis que casi todos desperdician. Qué valen en el Dofus moderno y cómo ajustarlas.',
                    'lead': 'Dos ranuras pesan más de lo que parece, y las dos suelen rellenarse con lo primero que había. Esto es lo que valen de verdad la mascota y el escudo.',
                    'body': '''
<h2>Tres cosas, dos ranuras</h2>
<p>Una mascota, una montura y un escudo no son adorno. La ranura de mascota admite una mascota o una montura, nunca las dos, y la de escudo admite un escudo. Entre las dos cargan tanto como un buen anillo, y son las últimas que se rellenan, con lo que uno tenía a mano. El optimizador lo nota enseguida: dale la lista completa y muchas veces te devolverá un equipo que no esperabas.</p>

<h2>Las mascotas llevan su bonus en los datos del juego</h2>
<p>En Dofus 3, la beta y Dofus 2, el bonus de cada mascota está escrito en los datos del juego, así que Dofus Fashionista lo lee directamente: un Miaumiau muestra su Potencia y su Huida, un Wauwau su Sabiduría, y el optimizador los trata como a cualquier otro objeto. La trampa está de tu lado, no del suyo: una mascota solo da esas cifras mientras la cuidas. El equipo da por hecho una mascota en forma.</p>

<h2>La montura ocupa la ranura de la mascota</h2>
<p>Una montura no es una ranura aparte: va donde va la mascota, así que cada montura que consideras es una mascota a la que renuncias. En Dofus 3, la beta y Dofus 2, la mayor parte de esa ranura son monturas, y sus características no son menores, justo por eso la elección merece un minuto y no una costumbre.</p>
<p>Seguramente no las tienes todas, así que en Dofus 3, la beta y Dofus 2, Dofus Fashionista te deja apagar las familias que no puedes montar: Dragopavos, Mulaguas y Vuelocerontes tienen su propia casilla en las opciones del build. Desmarca lo que no tengas y la solución pasa a ser algo que puedes equipar hoy mismo.</p>

<h2>El escudo es una ranura de verdad</h2>
<p>Aquí los escudos son equipo normal: aportan resistencia, a veces vitalidad o daño, y el optimizador los compara con todo lo demás. Una sola casilla los incluye o los excluye, lo que viene bien cuando preparas un modo en el que prefieres no gastar esa ranura.</p>

<h2>Ajustarlo bien en la herramienta</h2>
<p>Empieza por decir la verdad sobre lo que tienes: apaga las familias de monturas que te falten y decide si entran los escudos. Luego deja elegir al optimizador. Si una mascota o una montura te sorprende, abre su página y lee lo que da de verdad antes de descartarla.</p>

<p><em>¿No sabes cuánto vale tu ranura de mascota? <a href="/setup/">Deja que el optimizador decida.</a></em></p>
''',
                },
                'pt': {
                    'title': 'Mascotes, montarias e escudos: os espaços que ficam vazios',
                    'desc': 'O espaço de mascote e o de escudo são atributos de graça que quase todo build desperdiça. O que valem no Dofus moderno e como ajustá-los.',
                    'lead': 'Dois espaços pesam mais do que parece, e os dois costumam ser preenchidos com o que estava sobrando. Veja o que valem de verdade a mascote e o escudo.',
                    'body': '''
<h2>Três coisas, dois espaços</h2>
<p>Mascote, montaria e escudo não são enfeite. O espaço de mascote aceita uma mascote ou uma montaria, nunca as duas, e o de escudo aceita um escudo. Juntos, carregam tanto quanto um bom anel, e são os dois espaços que a gente preenche por último, com o que tinha à mão. O otimizador percebe na hora: dê a lista inteira a ele e muitas vezes você recebe um build que não esperava.</p>

<h2>As mascotes trazem o bônus nos dados do próprio jogo</h2>
<p>No Dofus 3, no beta e no Dofus 2, o bônus de cada mascote está escrito nos dados do jogo, então o Fashionista lê direto: um Miaw mostra sua Potência e sua Fuga, um Awaw sua Sabedoria, e o otimizador os trata como qualquer outro item. A pegadinha é do seu lado, não do dele: a mascote só dá esses números enquanto é cuidada. O build pressupõe uma mascote em dia.</p>

<h2>A montaria ocupa o espaço da mascote</h2>
<p>Montaria não é um espaço separado: ela vai onde a mascote iria, então cada montaria considerada é uma mascote abandonada. No Dofus 3, no beta e no Dofus 2, a maior parte desse espaço é de montarias, e os atributos delas não são pouca coisa, e é exatamente por isso que a escolha merece um minuto em vez de virar hábito.</p>
<p>Você provavelmente não tem todas, então no Dofus 3, no beta e no Dofus 2 o Fashionista deixa desligar as famílias que você não monta: Dragoperus, Marmulas e Vulkórnios têm cada um sua caixa nas opções do build. Desmarque o que não tem e a solução vira algo que dá para equipar hoje.</p>

<h2>Escudo é um espaço de verdade</h2>
<p>Aqui os escudos são equipamento comum: dão resistência, às vezes vitalidade ou dano, e o otimizador os compara com o resto. Uma única caixa os inclui ou exclui, o que ajuda quando você monta para um modo em que prefere não gastar o espaço.</p>

<h2>Acertando isso na ferramenta</h2>
<p>Comece dizendo a verdade sobre o que você tem: desligue as famílias de montaria que faltam e decida se os escudos entram. Depois deixe o otimizador escolher. Se uma mascote ou uma montaria surpreender você, abra a página dela e leia o que ela dá de verdade antes de descartar.</p>

<p><em>Não sabe quanto vale seu espaço de mascote? <a href="/setup/">Deixe o otimizador decidir.</a></em></p>
''',
                },
                'de': {
                    'title': 'Vertraute, Reittiere und Schilde: die Plätze, die leer bleiben',
                    'desc': 'Vertrautenplatz und Schildplatz sind geschenkte Werte, die die meisten Builds verschenken. Was sie bringen und wie du sie einstellst.',
                    'lead': 'Zwei Plätze wiegen schwerer als gedacht, und beide werden meist mit dem gefüllt, was gerade herumlag. Das ist ihr echter Wert.',
                    'body': '''
<h2>Drei Dinge, zwei Plätze</h2>
<p>Vertrauter, Reittier und Schild sind keine Deko. Auf den Vertrautenplatz passt entweder ein Vertrauter oder ein Reittier, nie beides, und auf den Schildplatz ein Schild. Zusammen tragen sie so viel wie ein guter Ring, und sie sind die beiden Plätze, die man zuletzt füllt, mit dem, was da war. Ein Optimierer merkt das sofort: Gib ihm die vollständige Auswahl, und du bekommst oft einen Build, mit dem du nicht gerechnet hast.</p>

<h2>Vertraute tragen ihren Bonus in den Spieldaten selbst</h2>
<p>In Dofus 3, der Beta und Dofus 2 steht der Bonus jedes Vertrauten in den Spieldaten, der Fashionista liest ihn also direkt: Ein Maunzmiez zeigt seine Schlagkraft und sein Ausweichen, ein SchnuffWuff seine Weisheit, und der Optimierer behandelt sie wie jedes andere Teil. Der Haken liegt bei dir, nicht beim Werkzeug: Ein Vertrauter liefert diese Zahlen nur, solange er versorgt wird. Der Build setzt einen gesunden Vertrauten voraus.</p>

<h2>Das Reittier belegt den Vertrautenplatz</h2>
<p>Ein Reittier ist kein eigener Platz: Es sitzt dort, wo der Vertraute säße. Jedes Reittier, das du erwägst, ist also ein Vertrauter, auf den du verzichtest. In Dofus 3, der Beta und Dofus 2 besteht der größte Teil dieses Platzes aus Reittieren, und ihre Werte sind alles andere als nebensächlich, genau deshalb verdient die Wahl eine Minute statt einer Gewohnheit.</p>
<p>Du besitzt sicher nicht alle, deshalb kannst du in Dofus 3, der Beta und Dofus 2 die Familien abschalten, die du nicht reiten kannst: Dracotruter, Seequaggas und Naskäfer haben je ein eigenes Kästchen in den Build-Optionen. Schalte ab, was dir fehlt, und die Lösung wird zu etwas, das du heute anlegen kannst.</p>

<h2>Der Schild ist ein echter Platz</h2>
<p>Schilde sind hier ganz normale Ausrüstung: Sie bringen Resistenz, manchmal Vitalität oder Schaden, und der Optimierer wägt sie gegen alles andere ab. Ein einziges Kästchen nimmt sie hinein oder heraus, praktisch, wenn du für einen Modus baust, in dem du den Platz lieber sparst.</p>

<h2>Im Werkzeug richtig einstellen</h2>
<p>Sag zuerst ehrlich, was du besitzt: Schalte die Reittierfamilien ab, die dir fehlen, und entscheide über die Schilde. Dann lass den Optimierer wählen. Überrascht dich ein Vertrauter oder ein Reittier, öffne seine Seite und lies, was er wirklich gibt, bevor du ihn verwirfst.</p>

<p><em>Unklar, was dein Vertrautenplatz wert ist? <a href="/setup/">Lass den Optimierer entscheiden.</a></em></p>
''',
                },
            },
            'touch': {
                'en': {
                    'title': 'Pets, mounts and shields on Dofus Touch: the slots people leave empty',
                    'desc': "On Touch a pet is worth what you feed it, and the fed pet is its own entry. What the pet and shield slots are really worth, and how to set them.",
                    'lead': "On Touch the pet slot is not what the item list first suggests: a fed pet is a different item from the one you tame. Here is how to use that.",
                    'body': '''
<h2>Three things, two slots</h2>
<p>A pet, a mount and a shield are not decoration. The pet slot holds either a pet or a mount, never both, and the shield slot holds a shield. Between them they carry as much as a good ring, and they are the two slots people fill last, with whatever they happened to have.</p>

<h2>A Touch pet is worth what you feed it</h2>
<p>This is the part that catches people out. On Touch the backend carries no bonus for a feeding pet: the values a pet can reach come from the official encyclopedia, which publishes the maximum effects under hormone. So the Fashionista lists the fed pet as an item of its own, with the number in its name, like "Bow Meow (+110 Strength)" or "Bontarian Tofu (+2100 Initiative)". The catalogue holds [[pieces:maxed-pets]] of those maxed entries across [[pieces:fed-pets]] pets.</p>
<p>Read them for what they are: a target, not a purchase. The optimizer proposing "Wabbit (+110 Agility)" means the build wants an Agility Wabbit fed all the way, not that you can buy one at that value. If the feeding is not something you will do, exclude the entry and solve again.</p>

<h2>Mounts share the pet slot</h2>
<p>A mount goes where the pet goes, so every mount you consider is a pet you give up. Touch has a real mount roster in that slot, all of it Dragoturkeys, and the Fashionista gives them their own toggle in the build options. Turn it off if you have none and the solution becomes something you can equip today.</p>

<h2>Shields are a real slot</h2>
<p>Touch shields are ordinary equipment: resistance, sometimes vitality or damage, weighed against everything else. One switch includes or excludes them, and the values the tool uses are the ones a shield reaches when it is fed to level 100, so the same rule applies as for pets: the number assumes the work is done.</p>

<h2>Getting it right in the tool</h2>
<p>Decide what you are willing to feed, exclude the maxed entries you will never reach, switch off the Dragoturkeys if you own none, and let the optimizer work with what is left. A build you can actually assemble beats a better one on paper.</p>

<p><em>Ready to plan around a fed pet? <a href="/setup/">Build it here.</a></em></p>
''',
                },
                'fr': {
                    'title': "Familiers, montures et boucliers sur Dofus Touch : les emplacements qu'on laisse vides",
                    'desc': "Sur Touch, un familier vaut ce que tu lui donnes, et le familier gavé est un objet à part. Ce que valent le familier et le bouclier.",
                    'lead': "Sur Touch, l'emplacement familier n'est pas ce que la liste d'objets laisse croire : un familier gavé est un autre objet que celui que tu apprivoises. Voilà comment t'en servir.",
                    'body': '''
<h2>Trois objets, deux emplacements</h2>
<p>Un familier, une monture et un bouclier, ce n'est pas de la décoration. L'emplacement familier accueille soit un familier soit une monture, jamais les deux, et l'emplacement bouclier accueille un bouclier. À eux deux, ils portent autant qu'un bon anneau, et ce sont les deux emplacements qu'on boucle en dernier, avec ce qu'on avait sous la main.</p>

<h2>Sur Touch, un familier vaut ce que tu lui donnes</h2>
<p>C'est là que beaucoup se font avoir. Sur Touch, le backend ne porte aucun bonus pour un familier qui se nourrit : les valeurs qu'il peut atteindre viennent de l'encyclopédie officielle, qui publie les effets maximum sous hormone. Dofus Fashionista liste donc le familier gavé comme un objet à part entière, avec le chiffre dans son nom, du genre "Chacha (+110 Force)" ou "Tofu Bontarien (+2100 Initiative)". Le catalogue en compte [[pieces:maxed-pets]], répartis sur [[pieces:fed-pets]] familiers.</p>
<p>Lis-les pour ce qu'ils sont : un objectif, pas un achat. Si l'optimiseur te propose "Wabbit (+110 Agilité)", ça veut dire que le build veut un Wabbit agi gavé à fond, pas que tu peux en acheter un à cette valeur. Si le gavage n'est pas quelque chose que tu feras, exclus l'objet et relance.</p>

<h2>La monture prend la place du familier</h2>
<p>Une monture va là où irait le familier : chaque monture envisagée est un familier auquel tu renonces. Touch a une vraie sélection de montures sur cet emplacement, toutes des Dragodindes, et Dofus Fashionista leur donne leur case dans les options du build. Décoche-la si tu n'en as pas, et la solution devient équipable aujourd'hui.</p>

<h2>Le bouclier est un vrai emplacement</h2>
<p>Les boucliers Touch sont de l'équipement comme un autre : résistance, parfois vitalité ou dommages, mis en concurrence avec le reste. Une case les inclut ou les exclut, et les valeurs utilisées sont celles qu'un bouclier atteint une fois nourri jusqu'au niveau 100 : même règle que pour les familiers, le chiffre suppose le travail fait.</p>

<h2>Le régler correctement dans l'outil</h2>
<p>Décide ce que tu es prêt à gaver, exclus les versions maximales que tu n'atteindras jamais, coupe les Dragodindes si tu n'en as pas, et laisse l'optimiseur travailler avec ce qui reste. Un build que tu peux réellement assembler vaut mieux qu'un meilleur build sur le papier.</p>

<p><em>Prêt à construire autour d'un familier gavé ? <a href="/setup/">Fais-le ici.</a></em></p>
''',
                },
                'es': {
                    'title': 'Mascotas, monturas y escudos en Dofus Touch: las ranuras que se dejan vacías',
                    'desc': 'En Touch una mascota vale lo que le das, y la mascota cebada es un objeto aparte. Qué valen la ranura de mascota y la de escudo.',
                    'lead': 'En Touch la ranura de mascota no es lo que sugiere la lista de objetos: una mascota cebada es otro objeto distinto del que domas. Así se aprovecha.',
                    'body': '''
<h2>Tres cosas, dos ranuras</h2>
<p>Una mascota, una montura y un escudo no son adorno. La ranura de mascota admite una mascota o una montura, nunca las dos, y la de escudo admite un escudo. Entre las dos cargan tanto como un buen anillo, y son las últimas que se rellenan, con lo que uno tenía a mano.</p>

<h2>En Touch una mascota vale lo que le das</h2>
<p>Aquí es donde muchos se pierden. En Touch el backend no lleva ningún bonus para una mascota que se alimenta: los valores que puede alcanzar salen de la enciclopedia oficial, que publica los efectos máximos con hormona. Por eso Dofus Fashionista lista la mascota cebada como un objeto propio, con la cifra en el nombre, del tipo "Miaumiau (+110 Fuerza)" o "Tofu bontariano (+2100 Iniciativa)". El catálogo tiene [[pieces:maxed-pets]] de esas entradas al máximo, repartidas en [[pieces:fed-pets]] mascotas.</p>
<p>Léelas por lo que son: un objetivo, no una compra. Que el optimizador proponga "Wabbit (+110 Agilidad)" significa que el equipo quiere un Wabbit de agilidad cebado del todo, no que puedas comprar uno con ese valor. Si no vas a hacer ese trabajo, excluye la entrada y vuelve a calcular.</p>

<h2>La montura ocupa la ranura de la mascota</h2>
<p>La montura va donde iría la mascota: cada montura que consideras es una mascota a la que renuncias. Touch tiene una selección real de monturas en esa ranura, todas Dragopavos, y Dofus Fashionista les da su propia casilla en las opciones del build. Desmárcala si no tienes ninguno y la solución pasa a ser equipable hoy.</p>

<h2>El escudo es una ranura de verdad</h2>
<p>Los escudos de Touch son equipo normal: resistencia, a veces vitalidad o daño, comparados con todo lo demás. Una casilla los incluye o los excluye, y los valores que usa la herramienta son los que alcanza un escudo alimentado hasta el nivel 100: la misma regla que con las mascotas, la cifra da por hecho el trabajo hecho.</p>

<h2>Ajustarlo bien en la herramienta</h2>
<p>Decide qué estás dispuesto a cebar, excluye las versiones máximas que nunca alcanzarás, apaga los Dragopavos si no tienes ninguno y deja que el optimizador trabaje con lo que queda. Un equipo que puedes montar de verdad vale más que uno mejor sobre el papel.</p>

<p><em>¿Listo para planificar con una mascota cebada? <a href="/setup/">Constrúyelo aquí.</a></em></p>
''',
                },
                'pt': {
                    'title': 'Mascotes, montarias e escudos no Dofus Touch: os espaços que ficam vazios',
                    'desc': 'No Touch a mascote vale o que você dá a ela, e a mascote no máximo é um item à parte. O que valem os espaços de mascote e de escudo.',
                    'lead': 'No Touch o espaço de mascote não é o que a lista de itens sugere: uma mascote alimentada é outro item, diferente do que você doma. Veja como usar isso.',
                    'body': '''
<h2>Três coisas, dois espaços</h2>
<p>Mascote, montaria e escudo não são enfeite. O espaço de mascote aceita uma mascote ou uma montaria, nunca as duas, e o de escudo aceita um escudo. Juntos, carregam tanto quanto um bom anel, e são os últimos a serem preenchidos, com o que estava à mão.</p>

<h2>No Touch, a mascote vale o que você dá a ela</h2>
<p>É aqui que muita gente se perde. No Touch o backend não traz bônus nenhum para uma mascote que se alimenta: os valores que ela pode atingir vêm da enciclopédia oficial, que publica os efeitos máximos sob hormônio. Por isso o Fashionista lista a mascote alimentada como um item próprio, com o número no nome, tipo "Miaw (+110 Força)" ou "Tofu Bontariano (+2100 Iniciativa)". O catálogo tem [[pieces:maxed-pets]] dessas entradas no máximo, espalhadas por [[pieces:fed-pets]] mascotes.</p>
<p>Leia como o que são: uma meta, não uma compra. Se o otimizador propõe "Wabbit (+110 Agilidade)", isso quer dizer que o build quer um Wabbit de agilidade alimentado até o teto, não que dá para comprar um assim. Se você não vai fazer esse trabalho, exclua a entrada e calcule de novo.</p>

<h2>A montaria ocupa o espaço da mascote</h2>
<p>A montaria vai onde a mascote iria: cada montaria considerada é uma mascote abandonada. O Touch tem uma seleção real de montarias nesse espaço, todas Dragoperus, e o Fashionista dá a elas uma caixa própria nas opções do build. Desmarque se não tem nenhuma e a solução vira algo equipável hoje.</p>

<h2>Escudo é um espaço de verdade</h2>
<p>Os escudos do Touch são equipamento comum: resistência, às vezes vitalidade ou dano, comparados com o resto. Uma caixa os inclui ou exclui, e os valores usados são os que um escudo atinge alimentado até o nível 100: mesma regra das mascotes, o número pressupõe o trabalho feito.</p>

<h2>Acertando isso na ferramenta</h2>
<p>Decida o que está disposto a alimentar, exclua as versões no máximo que nunca vai alcançar, desligue os Dragoperus se não tem nenhum e deixe o otimizador trabalhar com o que sobra. Um build que você consegue montar vale mais que uma melhor no papel.</p>

<p><em>Pronto para planejar com uma mascote alimentada? <a href="/setup/">Monte aqui.</a></em></p>
''',
                },
                'de': {
                    'title': 'Vertraute, Reittiere und Schilde in Dofus Touch: die Plätze, die leer bleiben',
                    'desc': 'In Touch ist ein Vertrauter so viel wert wie das, was du fütterst. Was Vertrauten- und Schildplatz wirklich bringen.',
                    'lead': 'In Touch ist der Vertrautenplatz nicht das, was die Itemliste zuerst nahelegt: Ein gefütterter Vertrauter ist ein anderes Teil als der, den du zähmst. So nutzt du das.',
                    'body': '''
<h2>Drei Dinge, zwei Plätze</h2>
<p>Vertrauter, Reittier und Schild sind keine Deko. Auf den Vertrautenplatz passt entweder ein Vertrauter oder ein Reittier, nie beides, und auf den Schildplatz ein Schild. Zusammen tragen sie so viel wie ein guter Ring, und sie werden zuletzt gefüllt, mit dem, was gerade da war.</p>

<h2>In Touch zählt, was du fütterst</h2>
<p>Hier stolpern viele. In Touch trägt das Backend keinen Bonus für einen fütterbaren Vertrauten: Die erreichbaren Werte stehen in der offiziellen Enzyklopädie, die die Maximaleffekte unter Hormon veröffentlicht. Deshalb führt der Fashionista den gefütterten Vertrauten als eigenes Teil, mit der Zahl im Namen, etwa "Maunzmiez (+110 Stärke)" oder "Bonta-Tofu (+2100 Initiative)". Der Katalog enthält [[pieces:maxed-pets]] solcher Maximalvarianten, verteilt auf [[pieces:fed-pets]] Vertraute.</p>
<p>Lies sie als das, was sie sind: ein Ziel, kein Kauf. Schlägt der Optimierer "Wabbit (+110 Flinkheit)" vor, will der Build ein voll gefüttertes Flinkheits-Wabbit, nicht eines, das du so kaufen kannst. Wenn du das Füttern nicht auf dich nimmst, schließ das Teil aus und rechne neu.</p>

<h2>Das Reittier belegt den Vertrautenplatz</h2>
<p>Ein Reittier sitzt dort, wo der Vertraute säße: Jedes Reittier ist ein Vertrauter, auf den du verzichtest. Touch hat auf diesem Platz eine echte Auswahl an Reittieren, alles Dracotruter, und der Fashionista gibt ihnen ein eigenes Kästchen in den Build-Optionen. Schalte es ab, wenn du keinen hast, und die Lösung wird heute anlegbar.</p>

<h2>Der Schild ist ein echter Platz</h2>
<p>Touch-Schilde sind normale Ausrüstung: Resistenz, manchmal Vitalität oder Schaden, abgewogen gegen alles andere. Ein Kästchen nimmt sie hinein oder heraus, und die verwendeten Werte sind die, die ein Schild erreicht, wenn er bis Stufe 100 gefüttert wurde: dieselbe Regel wie bei Vertrauten, die Zahl setzt die Arbeit voraus.</p>

<h2>Im Werkzeug richtig einstellen</h2>
<p>Entscheide, was du zu füttern bereit bist, schließ die Maximalvarianten aus, die du nie erreichst, schalte die Dracotruter ab, wenn du keinen hast, und lass den Optimierer mit dem Rest arbeiten. Ein Build, den du wirklich zusammenbekommst, schlägt einen besseren auf dem Papier.</p>

<p><em>Bereit, um einen gefütterten Vertrauten herum zu planen? <a href="/setup/">Bau ihn hier.</a></em></p>
''',
                },
            },
            'retro': {
                'en': {
                    'title': 'Pets and shields on Dofus Retro: the slots people leave empty',
                    'desc': "Retro has pets and Dragoturkeys for one slot, and its shields only matter in PvP. What a fed pet is worth, and how to set both slots.",
                    'lead': "Retro plays these two slots by its own rules: a pet or a Dragoturkey, shields for PvP, and a pet that is worth exactly what you feed it.",
                    'body': '''
<h2>Two slots, not three</h2>
<p>On Retro the pet slot holds a pet or, from level 60, a Dragoturkey, the only mount family of this version. If you own none, turn them off in the build options. The shield slot is the other one people leave empty, and on Retro there is a good reason for that, which is not the same as no reason.</p>

<h2>A Retro pet is worth what you feed it</h2>
<p>Retro pets gain their stats by being fed. Ankama's item file gives the cap of almost every one of them, and The Fashionista turns each cap into an item of its own, with the number in the name, like "Bworky (+1000 Pods)" or "Minipoth (+800 Initiative)". There are [[pieces:maxed-pets]] of those maxed entries.</p>
<p>Treat them as a target, not a purchase: the optimizer picking a maxed pet means the build wants that pet fed all the way. If you will not do the feeding, exclude the entry and solve again.</p>

<h2>Shields are PvP gear here</h2>
<p>Retro shields only do their work in player versus player, so a build made for monsters gets nothing from the slot. The Fashionista follows that rule: a Retro preset built for PvM leaves shields out by default, and a PvP one brings them back. If you are theorycrafting for the arena, make sure the switch is on, because the shield roster is large and the optimizer will use it.</p>

<h2>Getting it right in the tool</h2>
<p>Decide the two questions before you solve: which pet you are actually willing to feed, and whether this build ever fights another player. Answer them in the build options and the solution stops containing gear you cannot use.</p>

<p><em>Building for Retro? <a href="/setup/">Set the two slots and solve.</a></em></p>
''',
                },
                'fr': {
                    'title': "Familiers et boucliers sur Dofus Retro : les emplacements qu'on laisse vides",
                    'desc': "Sur Retro, familiers et Dragodindes se partagent un emplacement, et les boucliers ne servent qu'en PvP. Ce que vaut un familier gavé.",
                    'lead': "Le Retro joue ces deux emplacements avec ses propres règles : un familier ou une Dragodinde, des boucliers pour le PvP, et un familier qui vaut exactement ce que tu lui donnes.",
                    'body': '''
<h2>Deux emplacements, pas trois</h2>
<p>Sur Retro, l'emplacement familier accueille un familier ou, dès le niveau 60, une Dragodinde, la seule famille de montures de cette version. Si tu n'en as pas, désactive-les dans les options du build. Le bouclier est l'autre qu'on laisse vide, et sur Retro il y a une bonne raison à ça, ce qui n'est pas la même chose qu'aucune raison.</p>

<h2>Sur Retro, un familier vaut ce que tu lui donnes</h2>
<p>Les familiers Retro gagnent leurs stats en mangeant. Le fichier d'objets d'Ankama donne le plafond de presque tous, et Dofus Fashionista transforme chaque plafond en objet à part entière, avec le chiffre dans le nom, du genre "Bworky (+1000 Pods)" ou "Minipoth (+800 Initiative)". Il y en a [[pieces:maxed-pets]].</p>
<p>Prends-les comme un objectif, pas comme un achat : si l'optimiseur choisit un familier gavé, c'est que le build veut ce familier nourri à fond. Si tu ne feras pas le gavage, exclus l'objet et relance.</p>

<h2>Ici, le bouclier est du matériel PvP</h2>
<p>Les boucliers Retro ne font leur travail qu'en joueur contre joueur : un build fait pour les monstres ne tire rien de cet emplacement. Dofus Fashionista suit cette règle : un préréglage Retro orienté PvM laisse les boucliers de côté par défaut, un préréglage PvP les remet. Si tu theorycraftes pour l'arène, vérifie que la case est cochée, parce que la sélection de boucliers est large et que l'optimiseur s'en servira.</p>

<h2>Le régler correctement dans l'outil</h2>
<p>Tranche deux questions avant de lancer : quel familier tu es réellement prêt à gaver, et si ce build affrontera un jour un autre joueur. Réponds-y dans les options du build, et la solution cesse de contenir du stuff que tu ne peux pas utiliser.</p>

<p><em>Tu construis sur Retro ? <a href="/setup/">Règle les deux emplacements et lance.</a></em></p>
''',
                },
                'es': {
                    'title': 'Mascotas y escudos en Dofus Retro: las ranuras que se dejan vacías',
                    'desc': 'En Retro, mascotas y Dragopavos comparten ranura, y los escudos solo cuentan en PvP. Cuánto vale una mascota cebada y cómo ajustar las dos ranuras.',
                    'lead': 'Retro juega estas dos ranuras con sus propias reglas: una mascota o un Dragopavo, escudos para PvP y una mascota que vale exactamente lo que le das.',
                    'body': '''
<h2>Dos ranuras, no tres</h2>
<p>En Retro la ranura de mascota lleva una mascota o, desde el nivel 60, un Dragopavo, la única familia de monturas de esta versión. Si no tienes ninguno, desactívalos en las opciones del build. El escudo es la otra que se deja vacía, y en Retro hay un buen motivo, que no es lo mismo que ninguno.</p>

<h2>En Retro una mascota vale lo que le das</h2>
<p>Las mascotas de Retro ganan sus características comiendo. El archivo de objetos de Ankama da el tope de casi todas, y Dofus Fashionista convierte cada tope en un objeto propio, con la cifra en el nombre, del tipo "Bworky (+1000 Pods)" o "Minipoth (+800 Iniciativa)". Hay [[pieces:maxed-pets]] de esas entradas.</p>
<p>Tómalas como un objetivo, no como una compra: si el optimizador elige una mascota al máximo, es que el equipo la quiere cebada del todo. Si no vas a hacerlo, excluye la entrada y vuelve a calcular.</p>

<h2>Aquí el escudo es material de PvP</h2>
<p>Los escudos de Retro solo hacen su trabajo en jugador contra jugador, así que un equipo pensado para monstruos no saca nada de esa ranura. Dofus Fashionista sigue esa regla: un preajuste Retro orientado a PvM deja los escudos fuera por defecto, y uno de PvP los devuelve. Si preparas la arena, comprueba que la casilla esté marcada, porque la selección de escudos es amplia y el optimizador la usará.</p>

<h2>Ajustarlo bien en la herramienta</h2>
<p>Resuelve dos preguntas antes de calcular: qué mascota estás dispuesto a cebar de verdad y si este equipo se enfrentará alguna vez a otro jugador. Contéstalas en las opciones del build y la solución dejará de incluir equipo que no puedes usar.</p>

<p><em>¿Construyes en Retro? <a href="/setup/">Ajusta las dos ranuras y calcula.</a></em></p>
''',
                },
                'pt': {
                    'title': 'Mascotes e escudos no Dofus Retro: os espaços que ficam vazios',
                    'desc': 'No Retro, mascotes e dragoperus dividem um espaço, e os escudos só contam no PvP. Quanto vale uma mascote alimentada e como ajustar os dois espaços.',
                    'lead': 'O Retro joga esses dois espaços com regras próprias: uma mascote ou um dragoperu, escudos para PvP e uma mascote que vale exatamente o que você dá a ela.',
                    'body': '''
<h2>Dois espaços, não três</h2>
<p>No Retro o espaço de mascote leva uma mascote ou, a partir do nível 60, um dragoperu, a única família de montarias desta versão. Se você não tem nenhum, desative-os nas opções do build. O escudo é o outro que fica vazio, e no Retro há um bom motivo, o que não é o mesmo que motivo nenhum.</p>

<h2>No Retro, a mascote vale o que você dá a ela</h2>
<p>As mascotes do Retro ganham atributos comendo. O arquivo de itens da Ankama dá o teto de quase todas, e o Fashionista transforma cada teto num item próprio, com o número no nome, tipo "Bworky (+1000 Pods)" ou "Minipoth (+800 Iniciativa)". São [[pieces:maxed-pets]] entradas assim.</p>
<p>Encare como meta, não como compra: se o otimizador escolhe uma mascote no máximo, é porque o build quer aquela mascote alimentada até o teto. Se você não vai fazer isso, exclua a entrada e calcule de novo.</p>

<h2>Aqui o escudo é equipamento de PvP</h2>
<p>Os escudos do Retro só funcionam em jogador contra jogador, então um build feito para monstros não tira nada desse espaço. O Fashionista segue essa regra: um preset Retro voltado ao PvM deixa os escudos de fora por padrão, e um de PvP os traz de volta. Se você planeja a arena, confira se a caixa está marcada, porque a seleção de escudos é grande e o otimizador vai usá-la.</p>

<h2>Acertando isso na ferramenta</h2>
<p>Resolva duas perguntas antes de calcular: qual mascote você está mesmo disposto a alimentar e se esse build vai enfrentar outro jogador algum dia. Responda nas opções do build e a solução para de trazer equipamento que você não pode usar.</p>

<p><em>Construindo no Retro? <a href="/setup/">Ajuste os dois espaços e calcule.</a></em></p>
''',
                },
                'de': {
                    'title': 'Vertraute und Schilde in Dofus Retro: die Plätze, die leer bleiben',
                    'desc': 'In Retro teilen sich Vertraute und Dracotruter einen Platz, und Schilde zählen nur im PvP. Was ein gefütterter Vertrauter bringt und wie du beides einstellst.',
                    'lead': 'Retro spielt diese beiden Plätze nach eigenen Regeln: Vertraute oder Dracotruter, Schilde fürs PvP und ein Vertrauter, der genau so viel wert ist wie das, was du fütterst.',
                    'body': '''
<h2>Zwei Plätze, nicht drei</h2>
<p>In Retro ist der Vertrautenplatz für Vertraute und ab Stufe 60 auch für Dracotruter da, die einzige Reittierfamilie dieser Version. Wenn du keine hast, schalte sie in den Build-Optionen aus. Der Schild ist der andere, der leer bleibt, und in Retro gibt es dafür einen guten Grund, was nicht dasselbe ist wie gar kein Grund.</p>

<h2>In Retro zählt, was du fütterst</h2>
<p>Retro-Vertraute bekommen ihre Werte durchs Füttern. Ankamas Item-Datei nennt für fast jeden die Obergrenze, und der Fashionista macht aus jeder ein eigenes Teil, mit der Zahl im Namen, etwa "Bworky (+1000 Pods)" oder "Minipoth (+800 Initiative)". Es sind [[pieces:maxed-pets]] solcher Einträge.</p>
<p>Nimm sie als Ziel, nicht als Kauf: Wählt der Optimierer einen Maximalvertrauten, will der Build genau diesen Vertrauten voll gefüttert. Wenn du das nicht machst, schließ den Eintrag aus und rechne neu.</p>

<h2>Der Schild ist hier PvP-Ausrüstung</h2>
<p>Retro-Schilde wirken nur im Spieler-gegen-Spieler, ein Build gegen Monster holt aus dem Platz also nichts. Der Fashionista folgt dieser Regel: Eine Retro-Vorlage für PvM lässt Schilde standardmäßig weg, eine PvP-Vorlage bringt sie zurück. Wer für die Arena plant, sollte das Kästchen prüfen, denn die Schildauswahl ist groß und der Optimierer nutzt sie.</p>

<h2>Im Werkzeug richtig einstellen</h2>
<p>Klär zwei Fragen, bevor du rechnest: welchen Vertrauten du wirklich füttern willst, und ob dieser Build je gegen einen anderen Spieler antritt. Beantworte sie in den Build-Optionen, und die Lösung enthält keine Ausrüstung mehr, die du nicht nutzen kannst.</p>

<p><em>Baust du für Retro? <a href="/setup/">Stell die beiden Plätze ein und rechne.</a></em></p>
''',
                },
            },
        },
    },

    # ------------------------------------------------------------------ #
    'gearing-a-healer': {
        'published': '2026-08-17',
        'i18n': {
            'en': {
                'title': 'Gearing a healer: what actually raises your heals',
                'desc': "A heal scales with the characteristic of its element and takes the Heals stat flat. Power and +Damage do nothing for it. How to gear a healer.",
                'lead': "Healing is not damage, and the stats that raise it are not the ones that raise damage. Here is what your heals really depend on, and how to weight them.",
                'body': '''
<h2>What a heal is made of</h2>
<p>A healing spell has a <strong>base heal</strong>, the numbers written on the spell. Two things change it. The characteristic of the spell's element scales that base, the same way it scales damage: a fire heal follows Intelligence, a water heal follows Chance, and so on. Then the <strong>Heals</strong> stat from your gear is added on top, flat, once per heal.</p>
<p>That is why the two stats suit different spells. A spell with a big base gains most from the characteristic, because the percentage applies to a big number. A small heal you cast several times a turn gains most from Heals, because the flat bonus lands on every cast.</p>

<h2>What does nothing at all</h2>
<p>Power, which Retro labels % Damage, flat +Damage and +Critical Damage are damage stats. They do not touch a heal, and neither does +Damage in the element of your heal. A healer wearing damage gear is wearing statistics that never fire, which is the most common way to build one badly.</p>

<h2>Critical heals</h2>
<p>A heal can crit, and its critical line is simply a higher base. Critical hits are worth having on a healer exactly when the spell's critical heal is meaningfully bigger than its normal one, and worth ignoring when it is not. The spell page shows both lines side by side.</p>

<h2>Heals written as a share of life</h2>
<p>Some spells restore a percentage of the target's health instead of a number of points. Those do not read your characteristics or your Heals stat at all: there is nothing to gear for them. If your kit leans on that kind of spell, put the gear where it does something else.</p>

<h2>A dead healer heals nothing</h2>
<p>Vitality and resistances are not a distraction on a support build, they are part of the job. So is AP: one more cast per turn is worth more than a few points of Heals, and unlike Heals it also buys you the freedom to move and still act.</p>

<h2>How to weight it here</h2>
<p>Put real weight on Heals and on the characteristic of your heal's element, keep AP as a minimum rather than a weight, and leave Power and +Damage at zero unless you also attack. The optimizer will otherwise happily hand you a damage set: nothing tells it that your Intelligence is there to heal rather than to burn.</p>

<p><em>Gearing a healer? <a href="/setup/">Weight your heals here.</a></em></p>
''',
            },
            'fr': {
                'title': "Stuff de soigneur : ce qui augmente vraiment tes soins",
                'desc': "Un soin suit la caractéristique de son élément et reçoit un bonus fixe de Soins. La Puissance et les Dommages n'y font rien. Comment stuffer un soigneur.",
                'lead': "Soigner n'est pas taper, et les stats qui augmentent les soins ne sont pas celles qui augmentent les dégâts. Voici de quoi dépend vraiment ton soin, et comment le peser.",
                'body': '''
<h2>De quoi un soin est fait</h2>
<p>Un sort de soin a une <strong>base</strong>, les nombres écrits sur le sort. Deux choses la modifient. La caractéristique de l'élément du sort multiplie cette base, exactement comme elle multiplie les dégâts : un soin de feu suit l'Intelligence, un soin d'eau suit la Chance, et ainsi de suite. Ensuite la caractéristique <strong>Soins</strong> de ton stuff s'ajoute sous forme de bonus fixe, une fois par soin.</p>
<p>C'est pour cela que les deux stats ne servent pas les mêmes sorts. Un sort à grosse base profite surtout de la caractéristique, parce que le pourcentage s'applique à un grand nombre. Un petit soin lancé plusieurs fois par tour profite surtout des Soins, parce que le bonus fixe tombe à chaque lancer.</p>

<h2>Ce qui ne fait absolument rien</h2>
<p>La Puissance, que Retro nomme % de dommages, les Dommages fixes et les Dommages critiques sont des stats de dégâts. Ils ne touchent pas un soin, et les Dommages dans l'élément de ton soin non plus. Un soigneur en stuff de dégâts porte des statistiques qui ne se déclenchent jamais, et c'est la façon la plus courante de rater ce build.</p>

<h2>Les soins critiques</h2>
<p>Un soin peut être critique, et sa ligne critique est simplement une base plus haute. Les coups critiques valent donc le détour sur un soigneur exactement quand le soin critique du sort est nettement plus gros que le soin normal, et ne valent rien quand il ne l'est pas. La page du sort affiche les deux lignes côte à côte.</p>

<h2>Les soins écrits en pourcentage de vie</h2>
<p>Certains sorts rendent un pourcentage de la vie de la cible au lieu d'un nombre de points. Ceux-là ne lisent ni tes caractéristiques ni ta caractéristique Soins : il n'y a rien à stuffer pour eux. Si ton jeu repose sur ce genre de sort, mets le stuff là où il sert à autre chose.</p>

<h2>Un soigneur mort ne soigne pas</h2>
<p>La Vitalité et les résistances ne sont pas une distraction sur un build de support, elles font partie du travail. Les PA aussi : un lancer de plus par tour vaut mieux que quelques points de Soins, et contrairement aux Soins il t'achète la liberté de bouger et d'agir quand même.</p>

<h2>Comment le peser ici</h2>
<p>Mets un vrai poids sur les Soins et sur la caractéristique de l'élément de ton soin, garde les PA en minimum plutôt qu'en poids, et laisse la Puissance et les Dommages à zéro si tu ne tapes pas aussi. Sinon l'optimiseur te rendra volontiers une panoplie de dégâts : rien ne lui dit que ton Intelligence est là pour soigner et pas pour brûler.</p>

<p><em>Tu stuffes un soigneur ? <a href="/setup/">Pèse tes soins ici.</a></em></p>
''',
            },
            'es': {
                'title': 'Equipo de sanador: qué aumenta de verdad tus curaciones',
                'desc': "Una curación sigue la característica de su elemento y suma tus Curaciones en plano. La Potencia y los Daños no hacen nada. Así se equipa un sanador.",
                'lead': "Curar no es pegar, y las características que suben las curaciones no son las que suben el daño. Esto es de lo que depende tu curación, y cómo ponderarla.",
                'body': '''
<h2>De qué está hecha una curación</h2>
<p>Un hechizo de curación tiene una <strong>base</strong>, los números escritos en el hechizo. Dos cosas la cambian. La característica del elemento del hechizo multiplica esa base, igual que multiplica el daño: una curación de fuego sigue la Inteligencia, una de agua sigue la Suerte, y así. Luego la característica <strong>Curaciones</strong> de tu equipo se suma encima, en plano, una vez por curación.</p>
<p>Por eso las dos características sirven a hechizos distintos. Un hechizo con base grande aprovecha sobre todo la característica, porque el porcentaje cae sobre un número grande. Una curación pequeña que lanzas varias veces por turno aprovecha sobre todo Curaciones, porque el bonus plano entra en cada lanzamiento.</p>

<h2>Lo que no hace absolutamente nada</h2>
<p>Potencia, que Retro llama % de daños, Daños planos y Daños críticos son características de daño. No tocan una curación, ni tampoco los Daños en el elemento de tu curación. Un sanador con equipo de daño lleva características que nunca se disparan, y es la forma más común de arruinar este build.</p>

<h2>Curaciones críticas</h2>
<p>Una curación puede ser crítica, y su línea crítica es simplemente una base más alta. Los golpes críticos merecen la pena en un sanador exactamente cuando la curación crítica del hechizo es bastante mayor que la normal, y no merecen nada cuando no lo es. La página del hechizo muestra las dos líneas juntas.</p>

<h2>Curaciones escritas en porcentaje de vida</h2>
<p>Algunos hechizos devuelven un porcentaje de la vida del objetivo en vez de un número de puntos. Esos no leen tus características ni tu característica Curaciones: no hay nada que equipar para ellos. Si tu juego se apoya en ese tipo de hechizo, pon el equipo donde sirva para otra cosa.</p>

<h2>Un sanador muerto no cura</h2>
<p>La Vitalidad y las resistencias no son una distracción en un build de apoyo, son parte del trabajo. Los PA también: un lanzamiento más por turno vale más que unos puntos de Curaciones, y a diferencia de Curaciones te compra la libertad de moverte y actuar igual.</p>

<h2>Cómo ponderarlo aquí</h2>
<p>Pon peso real en Curaciones y en la característica del elemento de tu curación, deja los PA como mínimo en vez de como peso, y deja Potencia y Daños a cero si no pegas también. Si no, el optimizador te dará encantado un equipo de daño: nada le dice que tu Inteligencia está ahí para curar y no para quemar.</p>

<p><em>¿Equipas a un sanador? <a href="/setup/">Pondera tus curaciones aquí.</a></em></p>
''',
            },
            'pt': {
                'title': 'Equipamento de curandeiro: o que aumenta as suas curas',
                'desc': "Uma cura é multiplicada pela característica do seu elemento e soma o atributo Curas como valor fixo. Potência e Danos não contam. Como equipar um curandeiro.",
                'lead': "Curar não é bater, e os atributos que aumentam as curas não são os que aumentam o dano. Veja do que a sua cura realmente depende, e como ponderá-la.",
                'body': '''
<h2>Do que uma cura é feita</h2>
<p>Um feitiço de cura tem uma <strong>base</strong>, os números escritos no feitiço. Duas coisas a mudam. A característica do elemento do feitiço multiplica essa base, do mesmo modo que multiplica o dano: uma cura de fogo segue a Inteligência, uma de água segue a Sorte, e assim por diante. Depois o atributo <strong>Curas</strong> do seu equipamento é somado por cima, como valor fixo, uma vez por cura.</p>
<p>É por isso que os dois atributos servem a feitiços diferentes. Um feitiço de base grande aproveita sobretudo a característica, porque a porcentagem cai sobre um número grande. Uma cura pequena lançada várias vezes por turno aproveita sobretudo Curas, porque o bônus fixo entra em cada lançamento.</p>

<h2>O que não faz absolutamente nada</h2>
<p>Potência, que o Retro chama de % de dano, Danos fixos e Danos críticos são atributos de dano. Eles não tocam numa cura, e os Danos no elemento da sua cura também não. Um curandeiro com equipamento de dano usa atributos que nunca disparam, e essa é a maneira mais comum de errar este build.</p>

<h2>Curas críticas</h2>
<p>Uma cura pode ser crítica, e a sua linha crítica é simplesmente uma base mais alta. Os golpes críticos valem a pena num curandeiro exatamente quando a cura crítica do feitiço é bem maior que a normal, e não valem nada quando não é. A página do feitiço mostra as duas linhas lado a lado.</p>

<h2>Curas escritas em porcentagem de vida</h2>
<p>Alguns feitiços devolvem uma porcentagem da vida do alvo em vez de um número de pontos. Esses não leem as suas características nem o atributo Curas: não há nada a equipar para eles. Se o seu jogo se apoia nesse tipo de feitiço, ponha o equipamento onde ele sirva para outra coisa.</p>

<h2>Um curandeiro morto não cura</h2>
<p>Vitalidade e resistências não são uma distração num build de suporte, fazem parte do trabalho. Os PA também: um lançamento a mais por turno vale mais que alguns pontos de Curas, e ao contrário de Curas ele compra a liberdade de andar e ainda assim agir.</p>

<h2>Como ponderar isso aqui</h2>
<p>Ponha peso real em Curas e na característica do elemento da sua cura, guarde os PA como mínimo em vez de peso, e deixe Potência e Danos em zero se você não bater também. Caso contrário o otimizador vai entregar de bom grado um conjunto de dano: nada diz a ele que a sua Inteligência está ali para curar e não para queimar.</p>

<p><em>Está equipando um curandeiro? <a href="/setup/">Pondere as suas curas aqui.</a></em></p>
''',
            },
            'de': {
                'title': 'Heiler ausrüsten: was deine Heilung wirklich erhöht',
                'desc': "Eine Heilung folgt der Eigenschaft ihres Elements und nimmt den Wert Heilung flach dazu. Schlagkraft und Schaden tun nichts. So rüstest du einen Heiler aus.",
                'lead': "Heilen ist kein Schaden, und die Werte, die Heilung erhöhen, sind nicht die, die Schaden erhöhen. Davon hängt deine Heilung wirklich ab, und so gewichtest du sie.",
                'body': '''
<h2>Woraus eine Heilung besteht</h2>
<p>Ein Heilzauber hat eine <strong>Basis</strong>, die Zahlen, die auf dem Zauber stehen. Zwei Dinge verändern sie. Die Eigenschaft des Zauberelements skaliert diese Basis, genauso wie sie Schaden skaliert: eine Feuerheilung folgt der Intelligenz, eine Wasserheilung dem Glück, und so weiter. Dann kommt der Wert <strong>Heilung</strong> aus deiner Ausrüstung flach obendrauf, einmal pro Heilung.</p>
<p>Deshalb passen die beiden Werte zu verschiedenen Zaubern. Ein Zauber mit großer Basis profitiert vor allem von der Eigenschaft, weil der Prozentsatz auf eine große Zahl trifft. Eine kleine Heilung, die du mehrmals pro Runde wirkst, profitiert vor allem von Heilung, weil der flache Bonus bei jedem Wirken dazukommt.</p>

<h2>Was überhaupt nichts tut</h2>
<p>Schlagkraft, die in Retro % Schaden heißt, fester Schaden und kritischer Schaden sind Schadenswerte. Sie berühren eine Heilung nicht, und Schaden im Element deiner Heilung auch nicht. Ein Heiler in Schadensausrüstung trägt Werte, die niemals ausgelöst werden, und das ist der häufigste Weg, diesen Build zu verderben.</p>

<h2>Kritische Heilungen</h2>
<p>Eine Heilung kann kritisch sein, und ihre kritische Zeile ist einfach eine höhere Basis. Kritische Treffer lohnen sich auf einem Heiler genau dann, wenn die kritische Heilung des Zaubers deutlich größer ist als die normale, und lohnen sich nicht, wenn sie das nicht ist. Die Zauberseite zeigt beide Zeilen nebeneinander.</p>

<h2>Heilungen als Anteil des Lebens</h2>
<p>Manche Zauber geben einen Prozentsatz des Lebens des Ziels zurück statt einer Zahl von Punkten. Die lesen weder deine Eigenschaften noch deinen Wert Heilung: für sie gibt es nichts auszurüsten. Wenn dein Spiel auf solchen Zaubern beruht, setze die Ausrüstung dort ein, wo sie etwas anderes bewirkt.</p>

<h2>Ein toter Heiler heilt nicht</h2>
<p>Vitalität und Resistenzen sind auf einem Unterstützungsbuild keine Ablenkung, sie gehören zur Aufgabe. AP auch: ein Wirken mehr pro Runde ist mehr wert als ein paar Punkte Heilung, und anders als Heilung kauft es dir die Freiheit, dich zu bewegen und trotzdem zu handeln.</p>

<h2>Wie du es hier gewichtest</h2>
<p>Gib Heilung und der Eigenschaft deines Heilelements echtes Gewicht, halte AP als Minimum statt als Gewicht, und lass Schlagkraft und Schaden auf null, wenn du nicht auch angreifst. Sonst gibt dir der Optimierer bereitwillig ein Schadensset: nichts sagt ihm, dass deine Intelligenz zum Heilen da ist und nicht zum Brennen.</p>

<p><em>Rüstest du einen Heiler aus? <a href="/setup/">Gewichte deine Heilung hier.</a></em></p>
''',
            },
        },
    },
    'building-on-a-budget': {
        'published': '2026-08-17',
        'i18n': {
            'en': {
                'title': 'Building on a budget: craft it, farm it, or skip it',
                'desc': "The tool says how every piece of a set is obtained and can solve from what you already own. How to get a build you can actually assemble.",
                'lead': "A build is worth what you can actually wear. Here is what the tool tells you about getting the gear, and how to make it plan around what you already have.",
                'body': '''
<h2>The line under your build</h2>
<p>Under every solution the Fashionista prints one line about getting it, something like "4 craftable pieces, 3 pieces by drop only, the rarest at 0.35%". It is the first thing to read after the stats. Two builds can score the same and cost a month apart.</p>

<h2>Craftable is not the same as cheap</h2>
<p>A craftable piece means the recipe exists and the page lists it. It still needs the ingredients, and some of those are themselves rare drops. What craftable really buys you is <strong>certainty</strong>: you can plan it, farm the ingredients in any order, and you will get the item. A drop is a lottery ticket you buy with your evenings.</p>

<h2>The rarest rate is the real price</h2>
<p>When the data has it, the line names the rarest drop rate in the whole set. That number decides the plan more than any other: a set whose worst piece drops at 5% is a weekend, and one whose worst piece drops at 0.1% is a whole endeavor. If a build hangs on a single very rare item, look at what the second-best build costs before you commit to the first.</p>

<h2>Solve from what you own</h2>
<p>The tool can build from your own inventory instead of the whole game. Fill an inventory folder, then pick a mode in the build options: everything the game has, only what you own, or a mix that fills the gaps you leave open. "Only what you own" answers a different question, and often a more useful one: what is the best set I can wear <em>tonight</em>.</p>

<h2>Lock what you have, exclude what you will not chase</h2>
<p>Two switches do most of the work. Lock a piece you already own and the optimizer builds around it instead of proposing something you would have to buy. Exclude an item you will never farm and it stops coming back in every solution. A build you assemble beats a better one you never wear.</p>

<h2>Compare before you commit</h2>
<p>Once you have two candidates, put them side by side: the comparison shows what the second build gains and loses against the first, stat by stat. That is where you find out that the expensive set is worth 3% more damage, or 30%.</p>

<p><em>Want a set you can actually put together? <a href="/setup/">Start here.</a></em></p>
''',
            },
            'fr': {
                'title': "Construire avec un budget : craft, farm, ou tant pis",
                'desc': "L'outil dit comment chaque pièce s'obtient et sait optimiser à partir de ce que tu possèdes déjà. Comment sortir un build que tu peux vraiment assembler.",
                'lead': "Un build vaut ce que tu peux réellement porter. Voilà ce que l'outil te dit sur l'obtention du stuff, et comment lui faire prévoir avec ce que tu as déjà.",
                'body': '''
<h2>La ligne sous ton build</h2>
<p>Sous chaque solution, Dofus Fashionista écrit une ligne sur l'obtention, du genre "4 pièces craftables, 3 pièces uniquement en drop, la plus rare à 0,35 %". C'est la première chose à lire après les stats. Deux builds peuvent avoir le même score et un mois d'écart de coût.</p>

<h2>Craftable ne veut pas dire pas cher</h2>
<p>Une pièce craftable, c'est une recette qui existe et que la page affiche. Il faut quand même les ingrédients, et certains sont eux-mêmes des drops rares. Ce que le craft t'achète vraiment, c'est la <strong>certitude</strong> : tu peux planifier, farmer les ingrédients dans l'ordre que tu veux, et tu auras l'objet. Un drop, c'est un ticket de loterie payé en soirées.</p>

<h2>Le taux le plus rare est le vrai prix</h2>
<p>Quand la donnée existe, la ligne indique le taux de drop le plus rare de toute la panoplie. Ce chiffre décide du plan plus que n'importe quel autre : une panoplie dont la pire pièce tombe à 5 %, c'est un week-end ; à 0,1 %, c'est un chantier. Si un build repose sur un seul objet très rare, regarde ce que coûte le deuxième meilleur avant de t'engager sur le premier.</p>

<h2>Optimiser à partir de ce que tu as</h2>
<p>L'outil peut construire depuis ton propre inventaire plutôt que depuis tout le jeu. Remplis un dossier d'inventaire, puis choisis un mode dans les options du build : tout ce que le jeu propose, uniquement les objets de ton inventaire, ou un mélange qui comble les trous que tu laisses ouverts. "Uniquement les objets de mon inventaire" répond à une autre question, souvent plus utile : quel est le meilleur stuff que je peux porter <em>ce soir</em>.</p>

<h2>Verrouille ce que tu as, exclus ce que tu ne chasseras pas</h2>
<p>Deux réglages font l'essentiel. Verrouille une pièce que tu possèdes déjà et l'optimiseur construit autour au lieu de te proposer quelque chose à acheter. Exclus un objet que tu ne farmeras jamais et il cesse de revenir dans chaque solution. Un build que tu assembles vaut mieux qu'un meilleur build que tu ne portes jamais.</p>

<h2>Compare avant de t'engager</h2>
<p>Une fois deux candidats en main, mets-les côte à côte : la comparaison montre ce que le second gagne et perd face au premier, stat par stat. C'est là que tu découvres si la panoplie chère vaut 3 % de dommages en plus, ou 30 %.</p>

<p><em>Tu veux un stuff que tu peux vraiment monter ? <a href="/setup/">Commence ici.</a></em></p>
''',
            },
            'es': {
                'title': 'Construir con presupuesto: fabricar, farmear o dejarlo',
                'desc': 'La herramienta dice cómo se consigue cada pieza y puede optimizar con lo que ya tienes. Cómo sacar un build que puedas montar de verdad.',
                'lead': 'Un build vale lo que puedas llevar de verdad. Esto es lo que la herramienta te dice sobre conseguir las piezas, y cómo hacer que planifique con lo que ya tienes.',
                'body': '''
<h2>La línea debajo de tu build</h2>
<p>Debajo de cada solución, Dofus Fashionista escribe una línea sobre cómo conseguirlo, del tipo "4 piezas fabricables, 3 piezas solo por drop, la más rara al 0,35 %". Es lo primero que hay que leer después de las características. Dos builds pueden puntuar igual y costar un mes de diferencia.</p>

<h2>Fabricable no quiere decir barato</h2>
<p>Una pieza fabricable significa que la receta existe y la página la muestra. Aun así hacen falta los ingredientes, y algunos son drops raros. Lo que la fabricación te compra de verdad es <strong>certeza</strong>: puedes planificar, farmear los ingredientes en el orden que quieras, y tendrás el objeto. Un drop es un billete de lotería pagado con tus tardes.</p>

<h2>El porcentaje más raro es el precio real</h2>
<p>Cuando el dato existe, la línea nombra el drop más raro de todo el build. Ese número decide el plan más que ningún otro: un build cuya peor pieza cae al 5 % es un fin de semana; al 0,1 % es toda una odisea. Si un build depende de un único objeto rarísimo, compara el coste de los dos mejores builds antes de decidirte por el primero.</p>

<h2>Optimizar con lo que ya tienes</h2>
<p>La herramienta puede construir desde tu inventario en lugar de desde todo el juego. Rellena una carpeta de inventario y elige un modo en las opciones del build: todo lo que hay en el juego, solo lo que posees, o una mezcla que rellene las ranuras que dejes abiertas. "Solo lo que poseo" responde a otra pregunta, a menudo más útil: cuál es el mejor build que puedo llevar <em>esta noche</em>.</p>

<h2>Asegura lo que tienes, excluye lo que no vas a perseguir</h2>
<p>Dos ajustes hacen casi todo. Asegura una pieza que ya tienes y el optimizador construye a su alrededor en vez de proponerte algo que habría que comprar. Excluye un objeto que nunca vas a farmear y dejará de volver en cada solución. Un build que montas vale más que uno mejor que nunca llevas.</p>

<h2>Compara antes de decidir</h2>
<p>Con dos candidatos, ponlos lado a lado: la comparación muestra qué gana y qué pierde el segundo frente al primero, característica por característica. Ahí descubres si el build caro vale un 3 % más de daño, o un 30 %.</p>

<p><em>¿Quieres un build que puedas montar de verdad? <a href="/setup/">Empieza aquí.</a></em></p>
''',
            },
            'pt': {
                'title': 'Montar com orçamento: fabricar, farmar ou deixar pra lá',
                'desc': 'A ferramenta diz como cada peça é obtida e sabe otimizar com o que você já tem. Como sair com um build que dá para montar de verdade.',
                'lead': 'Um build vale o que você consegue mesmo vestir. Veja o que a ferramenta diz sobre conseguir as peças, e como fazê-la planejar com o que você já tem.',
                'body': '''
<h2>A linha embaixo do seu build</h2>
<p>Embaixo de cada solução, o Fashionista escreve uma linha sobre como consegui-la, do tipo "4 peças fabricáveis, 3 peças só por drop, a mais rara a 0,35%". É a primeira coisa a ler depois dos atributos. Dois builds podem pontuar igual e custar um mês de diferença.</p>

<h2>Fabricável não quer dizer barato</h2>
<p>Uma peça fabricável quer dizer que a receita existe e a página mostra. Ainda faltam os ingredientes, e alguns são drops raros. O que a fabricação compra de verdade é <strong>certeza</strong>: dá para planejar, farmar os ingredientes na ordem que quiser, e o item vem. Um drop é um bilhete de loteria pago com suas noites.</p>

<h2>A taxa mais rara é o preço real</h2>
<p>Quando o dado existe, a linha aponta o drop mais raro do conjunto inteiro. Esse número decide o plano mais que qualquer outro: um conjunto cuja pior peça cai a 5% é um fim de semana; a 0,1% é uma empreitada. Se um build depende de um único item raríssimo, veja quanto custa o segundo melhor build antes de se comprometer com o primeiro.</p>

<h2>Otimizar com o que você tem</h2>
<p>A ferramenta pode montar a partir do seu inventário em vez do jogo inteiro. Preencha uma pasta de inventário e escolha um modo nas opções do build: tudo o que o jogo tem, só o que você possui, ou uma mistura que preenche as lacunas que você deixar abertas. "Só o que eu tenho" responde a outra pergunta, muitas vezes mais útil: qual é o melhor build que consigo vestir <em>hoje à noite</em>.</p>

<h2>Trave o que você tem, exclua o que não vai caçar</h2>
<p>Dois ajustes fazem quase tudo. Trave uma peça que já tem e o otimizador constrói em volta dela em vez de propor algo para comprar. Exclua um item que nunca vai farmar e ele para de voltar em toda solução. Um build que você monta vale mais que um melhor que você nunca equipa.</p>

<h2>Compare antes de decidir</h2>
<p>Com dois candidatos, coloque-os lado a lado: a comparação mostra o que o segundo ganha e perde em relação ao primeiro, atributo por atributo. É ali que se descobre se o conjunto caro vale 3% a mais de dano, ou 30%.</p>

<p><em>Quer um build que dá para montar? <a href="/setup/">Comece aqui.</a></em></p>
''',
            },
            'de': {
                'title': 'Mit Budget bauen: herstellen, farmen oder sein lassen',
                'desc': 'Das Werkzeug sagt, wie jedes Teil zu bekommen ist, und rechnet auch mit dem, was du schon hast. So bekommst du einen Build, den du wirklich anlegen kannst.',
                'lead': 'Ein Build ist so viel wert, wie du tatsächlich tragen kannst. Das sagt dir das Werkzeug über die Beschaffung, und so plant es mit dem, was du schon besitzt.',
                'body': '''
<h2>Die Zeile unter deinem Build</h2>
<p>Unter jeder Lösung schreibt der Fashionista eine Zeile zur Beschaffung, etwa "4 herstellbare Teile, 3 Teile nur als Beute, das seltenste bei 0,35 %". Das ist das Erste, was man nach den Werten liest. Zwei Builds können gleich punkten und einen Monat auseinanderliegen.</p>

<h2>Herstellbar heißt nicht billig</h2>
<p>Herstellbar heißt, dass es ein Rezept gibt und die Seite es zeigt. Die Zutaten fehlen trotzdem, und manche davon sind selbst seltene Beute. Was das Handwerk dir wirklich kauft, ist <strong>Sicherheit</strong>: Du kannst planen, die Zutaten in beliebiger Reihenfolge farmen, und das Teil kommt. Beute ist ein Lottoschein, den du mit deinen Abenden bezahlst.</p>

<h2>Die seltenste Rate ist der echte Preis</h2>
<p>Wenn die Daten sie hergeben, nennt die Zeile die seltenste Fundrate des ganzen Sets. Diese Zahl bestimmt den Plan mehr als jede andere: Ein Set, dessen schlechtestes Teil bei 5 % fällt, ist ein Wochenende; bei 0,1 % ist es ein Kraftakt. Hängt ein Build an einem einzigen sehr seltenen Teil, sieh dir an, was der zweitbeste kostet, bevor du dich auf den ersten festlegst.</p>

<h2>Mit dem rechnen, was du hast</h2>
<p>Das Werkzeug kann aus deinem eigenen Inventar bauen statt aus dem ganzen Spiel. Füll einen Inventarordner und wähl dann in den Build-Optionen einen Modus: alles, was es im Spiel gibt, nur was du besitzt, oder eine Mischung, die die Lücken füllt, die du offen lässt. "Nur was ich besitze" beantwortet eine andere Frage, oft die nützlichere: Was ist der beste Build, den ich <em>heute Abend</em> tragen kann.</p>

<h2>Festlegen, was du hast, ausschließen, was du nicht jagst</h2>
<p>Zwei Schalter machen die Arbeit. Leg ein Teil fest, das du schon besitzt, und der Optimierer baut darum herum, statt dir etwas zum Kaufen vorzuschlagen. Schließ ein Teil aus, das du nie farmen wirst, und es taucht nicht in jeder Lösung wieder auf. Ein Build, den du zusammenbekommst, schlägt einen besseren, den du nie trägst.</p>

<h2>Vergleich, bevor du dich festlegst</h2>
<p>Hast du zwei Kandidaten, stell sie nebeneinander: Der Vergleich zeigt Wert für Wert, was der zweite gegenüber dem ersten gewinnt und verliert. Dort stellt sich heraus, ob das teure Set 3 % mehr Schaden bringt oder 30 %.</p>

<p><em>Willst du ein Set, das du wirklich zusammenbekommst? <a href="/setup/">Fang hier an.</a></em></p>
''',
            },
        },
    },
}



def _lang(code):
    """Normalize a Django language code (e.g. 'fr-fr') to one we ship."""
    if not code:
        return 'en'
    code = code.split('-')[0].lower()
    return code if code in ('en', 'fr', 'es', 'pt', 'de') else 'en'


def ordered_slugs():
    """Every guide slug, ORDER first."""
    return ORDER + [slug for slug in GUIDES if slug not in ORDER]


# Per-version guides carry 'i18n_by_group' instead of 'i18n'
_DEFAULT_GUIDE_GROUP = 'modern'


def _guide_group(guide, game_version):
    """The content group for a per-version guide, None for a plain one."""
    if 'i18n_by_group' not in guide:
        return None
    groups = guide.get('version_groups') or {}
    return groups.get(game_version, groups.get(main_game(game_version), _DEFAULT_GUIDE_GROUP))


def _guide_i18n(guide, game_version):
    group = _guide_group(guide, game_version)
    return guide['i18n_by_group'][group] if group is not None else guide['i18n']


def _guide_block(guide, lang, game_version):
    by_lang = _guide_i18n(guide, game_version)
    return by_lang.get(lang) or by_lang['en']


def is_version_specific(slug):
    """True when this guide's content depends on the game version."""
    guide = GUIDES.get(slug)
    return bool(guide and 'i18n_by_group' in guide)


def _name_own_version(text, game_version, named):
    """The tokens naming the page's own version, set to name another one."""
    token = '[[version:%s]]' % named
    if _SLOT_VERSION in text and _slot_catalogue(game_version)[0] == game_version:
        text = text.replace(_SLOT_VERSION, token)
    return text.replace('[[version]]', token)


def _reading(guide, game_version, named):
    """The page's fields in every language, its own version named as another, without its links' prefix."""
    for lang in ('en', 'fr', 'es', 'pt', 'de'):
        block = _guide_block(guide, lang, game_version)
        for field in ('title', 'desc', 'lead', 'body'):
            yield _fill_measured_numbers(
                _name_own_version(block.get(field, ''), game_version, named),
                game_version, lang)


def guide_canonical_version(slug, game_version='dofus3'):
    """The first version whose page reads like this one, dofus3 first; a beta the live game caught up with reads as live."""
    game_version = indexed_version(game_version)
    guide = GUIDES.get(slug)
    if guide is None:
        return 'dofus3'
    for version in version_keys():
        if version == game_version:
            return version
        if steps_aside(version):
            continue
        if all(own == other for own, other in zip_longest(
                _reading(guide, game_version, version),
                _reading(guide, version, version))):
            return version
    return game_version


def canonical_versions(slug):
    """Versions whose page of this guide is its own canonical."""
    return [version for version in version_keys()
            if guide_canonical_version(slug, version) == version]


_NAMED_DESC = {'en': '%s: %s', 'fr': '%s : %s', 'es': '%s: %s', 'pt': '%s: %s', 'de': '%s: %s'}


def head_title_and_desc(key, language_code, game_version='dofus3', canonical_version=None):
    """(title, desc) of the page head, the version named where a self-canonical page reads like another version's."""
    guide = GUIDES[key]
    lang = _lang(language_code)

    def fields(version):
        block = _guide_block(guide, lang, version)
        return tuple(_fill_measured_numbers(block[field], version, lang)
                     for field in ('title', 'desc'))

    title, desc = fields(game_version)
    if canonical_version is None:
        canonical_version = guide_canonical_version(key, game_version)
    versions = list(version_keys())
    if canonical_version != game_version or game_version == versions[0]:
        return title, desc
    others = [fields(version) for version in indexed_versions(versions)
              if version != game_version and main_of(version) != game_version]
    # Page titles carry the unaccented name in every language, as base.html does
    name = _version_name(game_version, 'en')
    if title in [other[0] for other in others]:
        title = '%s · %s' % (title, name)
    if desc in [other[1] for other in others]:
        desc = _NAMED_DESC[lang] % (name, desc)
    return title, desc


def results_title(title, game_version='dofus3'):
    """The title for a results page: one too long gives up what follows its colon and names its version."""
    lead, colon, _tail = title.partition(': ')
    if len(title) <= TITLE_LIMIT or not colon:
        return title
    lead, name = lead.rstrip(), _version_name(game_version, 'en')
    main = _version_name(main_of(game_version), 'en')
    if name in lead:
        return lead
    return lead.replace(main, name) if main in lead else '%s · %s' % (lead, name)


def list_guides(language_code, game_version='dofus3'):
    """Return [{slug, title, desc}] in display order for a language/version."""
    lang = _lang(language_code)
    out = []
    for key in ordered_slugs():
        block = _guide_block(GUIDES[key], lang, game_version)
        out.append({
            # `slug` differs per language, compare guides on `key`
            'key': key,
            'slug': slug_for(key, lang),
            'title': _fill_measured_numbers(block['title'], game_version, lang),
            'desc': _fill_measured_numbers(block['desc'], game_version, lang),
        })
    return out


# One URL slug per guide and language, the English one is the guide key
_SLUG_INDEX = None


def _slug_index():
    """Localised slug -> (guide key, language), built once."""
    global _SLUG_INDEX
    if _SLUG_INDEX is None:
        index = {}
        for key, per_language in GUIDE_SLUGS.items():
            for language, slug in per_language.items():
                index[slug] = (key, language)
        _SLUG_INDEX = index
    return _SLUG_INDEX


def resolve_slug(slug):
    """(guide key, language) for a URL slug, or (None, None) if unknown."""
    return _slug_index().get(slug, (None, None))


def slug_for(key, language_code):
    """URL slug of a guide in one language, the guide key if missing."""
    return GUIDE_SLUGS.get(key, {}).get(_lang(language_code)) or key


def alternate_slugs(key):
    """{language: slug} for every language a guide is published in."""
    return dict(GUIDE_SLUGS.get(key, {}))


def _version_specific_slugs():
    return [slug for slug in GUIDES if 'i18n_by_group' in GUIDES[slug]]


# [[spells:Iop]] for the page's version, [[spells:Iop:dofus3]] for another one
_MEASURED = re.compile(r'\[\[spells:([A-Za-z]+)(?::([a-z0-9]+))?\]\]')


# {(class, version): (spell table read, count)}
_SPELL_COUNTS = {}


def _usable_spell_count(char_class, game_version):
    """Spells the best turn panel can cast at level 200, counted again when the version's spell table changes."""
    from chardata import spell_combo
    from fashionistapulp.structure import (get_current_game_version,
                                           set_current_game_version)
    table = spell_combo.get_damage_spells_for_version(game_version)
    cached = _SPELL_COUNTS.get((char_class, game_version))
    if cached is not None and cached[0] is table:
        return cached[1]
    before = get_current_game_version()
    try:
        set_current_game_version(game_version)
        count = len(spell_combo.castable_spells(char_class, 200, game_version))
    finally:
        set_current_game_version(before)
    _SPELL_COUNTS[(char_class, game_version)] = (table, count)
    return count


_DIFFERING = '[[differing-spell-names]]'

# {'count': (spell tables read, count)}
_DIFFERING_COUNT = {}


def _differing_spell_names():
    """Spell names Dofus 3 and Dofus 2 do not share, over the classes both have, counted again when either spell table changes."""
    from chardata.spell_buffs import get_damage_spells_for_version
    from chardata.version_compat import filter_classes_for_version
    from fashionistapulp.dofus_constants import CHARACTER_CLASSES
    from fashionistapulp.structure import (get_current_game_version,
                                           set_current_game_version)
    versions = ('dofus3', 'dofus2')
    read = tuple(get_damage_spells_for_version(version) for version in versions)
    cached = _DIFFERING_COUNT.get('count')
    if cached is not None and all(old is new for old, new in zip(cached[0], read)):
        return cached[1]
    before = get_current_game_version()
    tables = {}
    try:
        for version, by_class in zip(versions, read):
            set_current_game_version(version)
            tables[version] = {
                char_class: {spell.name for spell in by_class.get(char_class, [])}
                for char_class in filter_classes_for_version(CHARACTER_CLASSES,
                                                             version)}
    finally:
        set_current_game_version(before)
    shared = set(tables['dofus2']) & set(tables['dofus3'])
    count = sum(len(tables['dofus3'][char_class] ^ tables['dofus2'][char_class])
                for char_class in shared)
    _DIFFERING_COUNT['count'] = (read, count)
    return count


# [[count:lock]], [[top:dodge:dofus]] and the like for the page's version, [[top:lock:nopet:touch]] for another one
_CATALOGUE = re.compile(
    r'\[\[(version|count|pieces|top|top-names|lines|name|level|trophy-condition)(?::([^\]]*))?\]\]')
_IF_CARRIED = re.compile(r'\[\[if:(\d+)(?::(lines|nolines))?\]\](.*?)\[\[/if\]\]', re.S)
_IF_MONSTERS = re.compile(r'\[\[if-monsters:([a-z-]+)\]\](.*?)\[\[/if-monsters\]\]', re.S)
_MONSTER_CONDITIONS = {'push-weak': 'push_damage_reduction < 0'}
# The version whose Dofus slot the piece tokens read
_SLOT_VERSION = '[[slot-version]]'
_READABLE_VERSIONS = re.compile(r'\[\[versions:(count|plain|prose|sets)\]\]')
_IF_READABLE = re.compile(r'\[\[if-readable:([a-z0-9]+)\]\](.*?)\[\[/if-readable\]\]', re.S)
_PROSE_BETA = {'en': 'the beta', 'fr': 'la bêta', 'es': 'la beta', 'pt': 'o beta', 'de': 'die Beta'}
_AND ={'en': 'and', 'fr': 'et', 'es': 'y', 'pt': 'e', 'de': 'und'}

# Ankama's item line, where it differs from the stat's own name
_ITEM_LINE = {
    'ch': {'en': '%s%% Critical', 'fr': '%s%% Critique', 'es': '%s %% crítico',
           'pt': '%s%% de crítico', 'de': '%s%% KT'},
}

_TROPHY_CONDITION = {
    'light_set': {
        'en': ' Some trophies carry a condition on the sets you wear: <strong>Set bonus &lt; %(limit)d</strong>. A set worn with two pieces counts as one set bonus and with three pieces as two, so these trophies leave room for very little set gear.',
        'fr': ' Certains trophées posent une condition sur les panoplies que tu portes : <strong>Bonus de panoplies &lt; %(limit)d</strong>. Une panoplie portée avec deux pièces compte pour un bonus, avec trois pour deux, donc ces trophées laissent très peu de place aux panoplies.',
        'es': ' Algunos trofeos ponen una condición a los sets que llevas: <strong>Bonus de sets &lt; %(limit)d</strong>. Un set llevado con dos piezas cuenta como un bonus y con tres como dos, así que estos trofeos dejan muy poco sitio a los sets.',
        'pt': ' Alguns troféus impõem uma condição aos conjuntos que você usa: <strong>Bônus de conjuntos &lt; %(limit)d</strong>. Um conjunto usado com duas peças conta como um bônus e com três como dois, então esses troféus deixam pouquíssimo espaço para conjuntos.',
        'de': ' Manche Trophäen stellen eine Bedingung an die Sets, die du trägst: <strong>Set-Bonus &lt; %(limit)d</strong>. Ein Set mit zwei getragenen Teilen zählt als ein Bonus, mit drei Teilen als zwei, also lassen diese Trophäen kaum Platz für Sets.',
    },
    'sets_equipped': {
        'en': ' Some trophies carry a condition on the sets you wear: <strong>Number of sets equipped &lt; %(limit)d</strong>. A set counts as equipped from its second piece on, whatever its size, so the condition limits how many sets you wear, not how many of their pieces.',
        'fr': ' Certains trophées posent une condition sur les panoplies que tu portes : <strong>Nombre de panoplies équipées &lt; %(limit)d</strong>. Une panoplie compte comme équipée dès sa deuxième pièce, quelle que soit sa taille : la condition limite le nombre de panoplies que tu portes, pas leur nombre de pièces.',
        'es': ' Algunos trofeos ponen una condición a los sets que llevas: <strong>Número de sets equipados &lt; %(limit)d</strong>. Un set cuenta como equipado desde su segunda pieza, sea cual sea su tamaño: la condición limita cuántos sets llevas, no cuántas piezas de cada uno.',
        'pt': ' Alguns troféus impõem uma condição aos conjuntos que você usa: <strong>Número de conjuntos equipados &lt; %(limit)d</strong>. Um conjunto conta como equipado a partir da segunda peça, seja qual for o tamanho: a condição limita quantos conjuntos você usa, não quantas peças de cada um.',
        'de': ' Manche Trophäen stellen eine Bedingung an die Sets, die du trägst: <strong>Anzahl der ausgerüsteten Sets &lt; %(limit)d</strong>. Ein Set zählt ab seinem zweiten Teil als ausgerüstet, egal wie groß es ist: Die Bedingung begrenzt, wie viele Sets du trägst, nicht wie viele Teile davon.',
    },
}


def _version_name(game_version, language):
    version = get_game_version(game_version)
    return 'Dofus %s' % version.seo_word if version.seo_word else version.label


def _scope_of(structure, item):
    """'pet', 'dofus' (Dofus, trophies, Prysmaradites) or 'worn'."""
    type_name = structure.get_type_name_by_id(item.type)
    return type_name.lower() if type_name in ('Pet', 'Dofus') else 'worn'


def _physical_item(item):
    """The branches of an OR item are one piece."""
    or_name = getattr(item, 'or_name', item.name)
    return or_name if or_name != item.name else item.id


_STAT_LINES = weakref.WeakKeyDictionary()


def _stat_lines(game_version, stat_key):
    """(item, scope, value) for every line of one stat in a version's catalogue."""
    from fashionistapulp.structure import get_structure
    structure = get_structure(game_version)
    by_stat = _STAT_LINES.setdefault(structure, {})
    if stat_key not in by_stat:
        stat = structure.get_stat_by_key(stat_key)
        by_stat[stat_key] = () if stat is None else tuple(
            (item, _scope_of(structure, item), value)
            for item in structure.get_available_items_list()
            for stat_id, value in item.stats
            if stat_id == stat.id and value)
    return by_stat[stat_key]


def _count(game_version, spec):
    """Pieces with a line of the stat: 'lock', losing it: '-lock', giving both: 'lock+dodge'."""
    def pieces(key, keep):
        return {_physical_item(item)
                for item, _scope, value in _stat_lines(game_version, key)
                if keep(value)}
    if '+' in spec:
        return len(set.intersection(*[pieces(key, lambda value: value > 0)
                                      for key in spec.split('+')]))
    if spec.startswith('-'):
        return len(pieces(spec[1:], lambda value: value < 0))
    return len(pieces(spec, lambda value: True))


def _pieces(game_version, group, type_name=None):
    """'pvp', 'maxed-pets' entries a feeding table gave, or 'fed-pets', the pets behind them."""
    from fashionistapulp.structure import get_structure
    structure = get_structure(game_version)
    if group == 'pvp':
        items = {item for stat in structure.get_stats_list() if 'pvp' in stat.key
                 for item, _scope, _value in _stat_lines(game_version, stat.key)}
        return len({_physical_item(item) for item in items
                    if type_name in (None, structure.get_type_name_by_id(item.type))})
    maxed = [item.name for item in structure.get_available_items_list()
             if _scope_of(structure, item) == 'pet' and ' (+' in item.name]
    return len(maxed) if group == 'maxed-pets' else len({name.split(' (+')[0] for name in maxed})


def _in_scope(where, scope):
    if scope == 'all':
        return True
    return where != 'pet' if scope == 'nopet' else where == scope


def _top(game_version, spec, scope):
    """(size, pieces) of the biggest line, '-dodge' for the biggest loss; scope 'nopet' is all but pets."""
    loss = spec.startswith('-')
    lines = [(item, abs(value))
             for item, where, value in _stat_lines(game_version, spec.lstrip('-'))
             if (value < 0) == loss and _in_scope(where, scope)]
    if not lines:
        return 0, []
    size = max(amount for _item, amount in lines)
    pieces, seen = [], set()
    for item, amount in sorted(lines, key=lambda line: (line[0].level,
                                                         line[0].ankama_id or 0)):
        if amount == size and _physical_item(item) not in seen:
            seen.add(_physical_item(item))
            pieces.append(item)
    return size, pieces


def _joined(texts, language):
    if len(texts) < 2:
        return ''.join(texts)
    return '%s %s %s' % (', '.join(texts[:-1]), _AND[language], texts[-1])


_HAS_TROPHIES = weakref.WeakKeyDictionary()


def _slot_catalogue(game_version):
    """(version, structure) the Dofus slot tokens read; a version without trophies reads the default version's."""
    from fashionistapulp.game_versions import DEFAULT_VERSION
    from fashionistapulp.structure import get_structure
    structure = get_structure(game_version)
    if structure not in _HAS_TROPHIES:
        _HAS_TROPHIES[structure] = any('Trophy' in item.flags
                                       for item in structure.get_available_items_list())
    if _HAS_TROPHIES[structure] or game_version == DEFAULT_VERSION:
        return game_version, structure
    # Retro numbers its items on its own, its 12712 is a ring
    return DEFAULT_VERSION, get_structure(DEFAULT_VERSION)


def _slot_item(game_version, ankama_id):
    """(version, structure, item), item None when that catalogue's Dofus slot has no such piece."""
    version, structure = _slot_catalogue(game_version)
    item = structure.get_item_by_ankama_id(ankama_id)
    if (item is None or item.removed
            or structure.get_type_name_by_id(item.type) != 'Dofus'):
        item = None
    return version, structure, item


def _has_lines(item):
    return any(value for _stat, value in item.stats)


def _item_lines(game_version, ankama_id, language):
    """'+15 Agility and +1% Critical', the piece's lines in Ankama's words."""
    from django.utils import translation
    from chardata.translation_util import localized_stat_name
    version, structure, item = _slot_item(game_version, ankama_id)
    if item is None:
        return ''
    texts = []
    with translation.override(language):
        for stat_id, value in item.stats:
            if not value:
                continue
            stat = structure.get_stat_by_id(stat_id)
            amount = '%+d' % int(round(value))
            if stat.key in _ITEM_LINE:
                texts.append(_ITEM_LINE[stat.key][language] % amount)
                continue
            name = str(localized_stat_name(stat.name, version))
            texts.append('%s%s%s' % (amount, '' if name.startswith('%') else ' ', name))
    return _joined(texts, language)


def _item_name(game_version, ankama_id, language):
    _version, structure, item = _slot_item(game_version, ankama_id)
    return '' if item is None else structure.get_item_name_in_language(item, language)


def _item_level(game_version, ankama_id):
    _version, _structure, item = _slot_item(game_version, ankama_id)
    return '' if item is None else str(item.level)


def _trophy_condition(game_version, language):
    """The set condition some trophies carry; a version without trophies reads the default version's."""
    _version, structure = _slot_catalogue(game_version)
    items = structure.get_available_items_list()
    caps = set()
    for item in items:
        for kind in _TROPHY_CONDITION:
            cap = item.weird_conditions.get(kind)
            if cap:
                caps.add((kind, 2 if cap is True else cap))
    return ''.join(_TROPHY_CONDITION[kind][language] % {'limit': cap + 1}
                   for kind, cap in sorted(caps))


def _fill_catalogue_numbers(text, game_version, language):
    def resolve(match):
        kind, args = match.group(1), (match.group(2) or '').split(':')
        version = args.pop() if args[-1] in GAME_VERSIONS else game_version
        try:
            if kind == 'version':
                return _version_name(version, language)
            if kind == 'count':
                return str(_count(version, args[0]))
            if kind == 'pieces':
                return str(_pieces(version, *args))
            if kind == 'top':
                return str(_top(version, *args)[0])
            if kind == 'top-names':
                from fashionistapulp.structure import get_structure
                structure = get_structure(version)
                return ', '.join(structure.get_item_name_in_language(item, language)
                                 for item in _top(version, *args)[1])
            if kind == 'lines':
                return _item_lines(version, int(args[0]), language)
            if kind == 'name':
                return _item_name(version, int(args[0]), language)
            if kind == 'level':
                return _item_level(version, int(args[0]))
            return _trophy_condition(version, language)
        except Exception:
            logger.exception('guide: cannot resolve %s on %s',
                             match.group(0), version)
            return ''
    return _CATALOGUE.sub(resolve, text)


def _keep_carried_passages(text, game_version):
    """[[if:ID]]...[[/if]] stays where the Dofus slot holds that piece; [[if:ID:lines]] also needs a line on it, [[if:ID:nolines]] none."""
    def keep(match):
        try:
            item = _slot_item(game_version, int(match.group(1)))[2]
        except Exception:
            logger.exception('guide: cannot resolve %s on %s',
                             match.group(0)[:40], game_version)
            item = None
        if item is None:
            return ''
        if match.group(2) and _has_lines(item) != (match.group(2) == 'lines'):
            return ''
        return match.group(3)
    return _IF_CARRIED.sub(keep, text)


_MONSTER_COUNTS = {}


def _monster_count(game_version, kind):
    from fashionistapulp.fashionista_config import get_items_db_path
    path = get_items_db_path(game_version)
    stamp = os.path.getmtime(path)
    cached = _MONSTER_COUNTS.get((game_version, kind))
    if cached is not None and cached[0] == stamp:
        return cached[1]
    connection = sqlite3.connect(pathlib.Path(path).as_uri() + '?mode=ro', uri=True)
    try:
        count = connection.execute(
            'SELECT COUNT(DISTINCT monster_ankama_id) FROM monster_grades WHERE %s'
            % _MONSTER_CONDITIONS[kind]).fetchone()[0]
    except sqlite3.OperationalError:
        count = 0
    finally:
        connection.close()
    _MONSTER_COUNTS[(game_version, kind)] = (stamp, count)
    return count


def _keep_monster_passages(text, game_version):
    def keep(match):
        try:
            count = _monster_count(game_version, match.group(1))
        except Exception:
            logger.exception('guide: cannot resolve %s on %s',
                             match.group(0)[:40], game_version)
            count = 0
        return match.group(2) if count else ''
    return _IF_MONSTERS.sub(keep, text)


def _fill_readable_versions(text, language):
    """The version count and lists the page's tokens ask for, and the passages for versions readers can reach."""
    lang = _lang(language)
    reachable = readable_versions.readable_keys()
    text = _IF_READABLE.sub(lambda match: match.group(2) if match.group(1) in reachable else '', text)

    def resolve(match):
        kind = match.group(1)
        if kind == 'count':
            return readable_versions.count_word(lang)
        if kind == 'plain':
            return readable_versions.version_names(lang, short=True, conjunction='')
        beta = _PROSE_BETA[lang]
        labels = {key: beta for key in reachable
                  if get_game_version(key).channel == 'beta' and main_of(key) == DEFAULT_VERSION}
        return readable_versions.version_names(lang, short=True, labels=labels)
    return _READABLE_VERSIONS.sub(resolve, text)


def _fill_measured_numbers(body, game_version, language='en'):
    """Replace the guide tokens with what the version's data says today."""
    if '[[' not in body:
        return body
    body = _fill_readable_versions(body, language)
    body = _keep_carried_passages(body, game_version)
    body = _keep_monster_passages(body, game_version)
    if _SLOT_VERSION in body:
        body = body.replace(_SLOT_VERSION,
                            '[[version:%s]]' % _slot_catalogue(game_version)[0])
    body = _fill_catalogue_numbers(body, game_version, _lang(language))
    body = fill_element_figures(body, game_version, _lang(language))
    body = fill_level_figures(body, game_version, _lang(language))
    if _DIFFERING in body:
        body = body.replace(_DIFFERING, str(_differing_spell_names()))

    def resolve(match):
        char_class, version = match.group(1), match.group(2) or game_version
        try:
            return str(_usable_spell_count(char_class, version))
        except Exception:
            logger.exception('guide: cannot count the spells of %s on %s',
                             char_class, version)
            return ''
    return _MEASURED.sub(resolve, body)


def _localize_body_links(body, game_version, language_code='en'):
    """Point the English guide links of a body at the page's language."""
    lang = _lang(language_code)
    for key in ordered_slugs():
        target = slug_for(key, lang)
        prefix = ''
        if game_version != 'dofus3' and key in _version_specific_slugs():
            prefix = '/%s' % game_version
        if target == key and not prefix:
            continue
        body = body.replace(
            'href="/guides/%s/"' % key,
            'href="%s/guides/%s/"' % (prefix, target))
    return body


def get_guide(slug, language_code, game_version='dofus3'):
    """{key, slug, title, desc, lead, body} by key or localised slug, or None."""
    guide = GUIDES.get(slug)
    if not guide:
        key, _language = resolve_slug(slug)
        if key is not None:
            slug = key
            guide = GUIDES.get(key)
    if not guide:
        return None
    lang = _lang(language_code)
    block = _guide_block(guide, lang, game_version)
    data = {
        'key': slug,
        'slug': slug_for(slug, lang),
        'published': guide['published'],
        'language': lang,
        'alternates': alternate_slugs(slug),
    }
    data.update(block)
    data['body'] = _localize_body_links(data['body'], game_version, lang)
    for field in ('title', 'desc', 'lead', 'body'):
        if field in data:
            data[field] = _fill_measured_numbers(data[field], game_version, lang)
    return data


def iter_content_blocks():
    """Yield (slug, group or None, lang, block) for every localized block."""
    for slug, guide in GUIDES.items():
        if 'i18n_by_group' in guide:
            for group, by_lang in guide['i18n_by_group'].items():
                for lang, block in by_lang.items():
                    yield slug, group, lang, block
        else:
            for lang, block in guide['i18n'].items():
                yield slug, None, lang, block
