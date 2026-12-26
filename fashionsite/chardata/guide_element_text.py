# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The texts of the guide 'Which element for my class?', one body per version group."""

import re

_TEXT = {
    'en': {
        'title': 'Which element for my class?',
        'desc': 'On [[version]], the second element is within 10% of the first for [[element:close]] of [[element:classes]] classes at level 200. The table, class by class.',
        'lead': 'Often, the honest answer is: the one you like. Here is how far apart the four elements really are for each class, and when the gap is wide enough to follow.',
        'table': '''
<h2>The table for [[version]]</h2>
<p>For each class: in bold, the element that gives the best turn at that level. Below it, the second one and how far behind it is.</p>
[[element:table]]
<p>At level 200, the second element is within 10% of the first for [[element:close]] of [[element:classes]] classes. And for [[element:changes]] of the [[element:classes]] classes, the best element is not the same at all four levels: an answer you got at level 50 may not hold at 200.</p>

<h2>How to read a gap</h2>
<ul>
<li><strong>Up to 10%:</strong> play what you like. The spells you enjoy and the gear you already own are better reasons to choose than this table.</li>
<li><strong>From 11 to 20%:</strong> the first element has a real edge. Take another one if you have a reason to.</li>
<li><strong>Over 20%:</strong> follow the table, unless you play for something other than damage.</li>
</ul>
''',
        'measure': '''
<h2>What was measured</h2>
<p>One turn: the best one the spells of the class allow against a single target, with the AP you usually have at that level. The gear is typical gear, equally good for all four elements: eight pieces of that level, without any set bonus, Dofus or pet. All your characteristic points go into the element.</p>

<h2>What it leaves out</h2>
<ul>
<li>The turns that follow, fights against several targets, range and placement.</li>
<li>The enemy's resistances. A target that is weak to your second element is enough to turn the table around.</li>
<li>Your weapon, your summons, your heals and your shields: only the damage of your spells counts here.</li>
<li>The gear that really exists for one element at your level.</li>
</ul>
<p>This is not a ranking of classes either: it compares the elements of one class with each other, never two classes.</p>

<h2>Try your two candidates</h2>
<p><a href="/setup/">Create a build</a> in each element at your own level, then <a href="/guides/comparing-builds/">compare them side by side</a>. If you are thinking of playing both at once, read <a href="/guides/mono-vs-multi-element/">mono or multi-element</a> first. The <a href="/sharedbuilds/">shared builds</a> show what other players chose for your class.</p>
''',
        'modern': '''
<h2>One spell of each pair</h2>
<p>Spells come in pairs, and you play one of the two. The turn measured here picks the better one for each element. If you keep the other one for its effect, your own gap will be different.</p>
''',
        'touch': '''
<h2>Dofus Touch has its own answer</h2>
<p>Dofus Touch balances its classes on its own. A table made for Dofus 3 says nothing about your class here, even when the spells have the same names.</p>
<p>One case the table cannot settle: the heals of an Eniripsa grow with Intelligence. If you play to heal, stay in fire, whatever the damage says.</p>
''',
        'retro': '''
<h2>On Dofus Retro, the element matters more</h2>
<p>Within 10% at level 200: [[element:close]] of [[element:classes]] classes here, [[element:close:dofus3]] of [[element:classes:dofus3]] on Dofus 3. Look at your class before you spend your points.</p>
<p>Your characteristics play a part too: on Dofus Retro, what a point costs depends on your class and on the characteristic you raise. The table takes that cost into account.</p>
<p>One case it cannot settle: the heals of an Eniripsa grow with Intelligence. If you play to heal, stay in fire, whatever the damage says.</p>
''',
    },
    'fr': {
        'title': 'Quel élément pour ma classe ?',
        'desc': "Sur [[version]], le deuxième élément frappe au plus 10 % moins fort que le premier pour [[element:close]] classes sur [[element:classes]] au niveau 200.",
        'lead': "Souvent, la réponse honnête est : celui qui te plaît. Voici l'écart réel entre les quatre éléments pour chaque classe, et à partir de quand il vaut la peine d'être suivi.",
        'table': '''
<h2>Le tableau pour [[version]]</h2>
<p>Pour chaque classe : en gras, l'élément qui donne le meilleur tour à ce niveau. En dessous, le deuxième et son retard sur le premier.</p>
[[element:table]]
<p>Au niveau 200, le deuxième élément inflige au plus 10 % de dégâts de moins que le premier pour [[element:close]] classes sur [[element:classes]]. Et pour [[element:changes]] classes sur [[element:classes]], le meilleur élément n'est pas le même aux quatre niveaux : une réponse trouvée au niveau 50 ne vaut pas forcément au niveau 200.</p>

<h2>Comment lire un écart</h2>
<ul>
<li><strong>Jusqu'à 10 % :</strong> joue ce qui te plaît. Les sorts que tu aimes et le stuff que tu as déjà sont de meilleures raisons de choisir que ce tableau.</li>
<li><strong>De 11 à 20 % :</strong> le premier élément a un vrai avantage. Prends-en un autre si tu as une raison de le faire.</li>
<li><strong>Plus de 20 % :</strong> suis le tableau, sauf si tu joues pour autre chose que les dégâts.</li>
</ul>
''',
        'measure': '''
<h2>Ce qui a été mesuré</h2>
<p>Un seul tour : le meilleur que permettent les sorts de la classe contre une seule cible, avec les PA qu'on a d'habitude à ce niveau. Le stuff est un stuff type, aussi bon pour les quatre éléments : huit pièces de ce niveau, sans bonus de panoplie, sans Dofus ni familier. Tous tes points de caractéristiques vont dans l'élément.</p>

<h2>Ce que ça laisse de côté</h2>
<ul>
<li>Les tours suivants, les combats contre plusieurs cibles, la portée et le placement.</li>
<li>Les résistances de l'ennemi. Une cible faible à ton deuxième élément suffit à renverser le tableau.</li>
<li>Ton arme, tes invocations, tes soins et tes boucliers : seuls les dégâts de tes sorts comptent ici.</li>
<li>Le stuff qui existe vraiment pour un élément à ton niveau.</li>
</ul>
<p>Ce n'est pas non plus un classement des classes : on compare les éléments d'une même classe entre eux, jamais deux classes.</p>

<h2>Essaie tes deux candidats</h2>
<p><a href="/setup/">Crée un build</a> dans chaque élément à ton niveau, puis <a href="/guides/comparing-builds/">compare-les côte à côte</a>. Si tu penses jouer les deux à la fois, lis d'abord <a href="/guides/mono-vs-multi-element/">mono ou multi-élément</a>. Les <a href="/sharedbuilds/">builds partagés</a> montrent ce que d'autres joueurs ont choisi pour ta classe.</p>
''',
        'modern': '''
<h2>Un sort par paire</h2>
<p>Les sorts vont par paires, et tu joues l'un des deux. Le tour mesuré ici prend le meilleur des deux pour chaque élément. Si tu gardes l'autre pour son effet, ton écart à toi sera différent.</p>
''',
        'touch': '''
<h2>Dofus Touch a sa propre réponse</h2>
<p>Dofus Touch équilibre ses classes de son côté. Un tableau fait pour Dofus 3 ne dit rien de ta classe ici, même quand les sorts portent le même nom.</p>
<p>Un cas que le tableau ne peut pas trancher : les soins d'un Eniripsa augmentent avec l'Intelligence. Si tu joues pour soigner, reste feu, quoi que disent les dégâts.</p>
''',
        'retro': '''
<h2>Sur Dofus Retro, l'élément compte davantage</h2>
<p>Avec un écart de dégâts d'au plus 10 % au niveau 200 : [[element:close]] classes sur [[element:classes]] ici, [[element:close:dofus3]] sur [[element:classes:dofus3]] sur Dofus 3. Regarde ta classe avant de dépenser tes points.</p>
<p>Tes caractéristiques jouent aussi : sur Dofus Retro, le coût d'un point dépend de ta classe et de la caractéristique que tu montes. Le tableau tient compte de ce coût.</p>
<p>Un cas qu'il ne peut pas trancher : les soins d'un Eniripsa augmentent avec l'Intelligence. Si tu joues pour soigner, reste feu, quoi que disent les dégâts.</p>
''',
    },
    'es': {
        'title': '¿Qué elemento para mi clase?',
        'desc': 'En [[version]], el segundo elemento queda a un 10 % o menos del primero en [[element:close]] de [[element:classes]] clases en el nivel 200. La tabla por clase.',
        'lead': 'Muchas veces, la respuesta honesta es: el que te guste. Aquí tienes la distancia real entre los cuatro elementos en cada clase, y a partir de cuándo merece la pena hacerle caso.',
        'table': '''
<h2>La tabla para [[version]]</h2>
<p>Para cada clase: en negrita, el elemento que da el mejor turno en ese nivel. Debajo, el segundo y lo que le falta para alcanzarlo.</p>
[[element:table]]
<p>En el nivel 200, el segundo elemento queda a un 10 % o menos del primero en [[element:close]] de [[element:classes]] clases. Y en [[element:changes]] de las [[element:classes]] clases, el mejor elemento no es el mismo en los cuatro niveles: una respuesta que vale en el nivel 50 puede no valer en el 200.</p>

<h2>Cómo leer una diferencia</h2>
<ul>
<li><strong>Hasta un 10 %:</strong> juega lo que te guste. Los hechizos que disfrutas y el equipo que ya tienes son mejores motivos para elegir que esta tabla.</li>
<li><strong>Del 11 al 20 %:</strong> el primer elemento tiene una ventaja real. Elige otro si tienes un motivo.</li>
<li><strong>Más del 20 %:</strong> sigue la tabla, salvo que juegues para algo que no sea hacer daño.</li>
</ul>
''',
        'measure': '''
<h2>Qué se ha medido</h2>
<p>Un solo turno: el mejor que permiten los hechizos de la clase contra un solo objetivo, con los PA habituales en ese nivel. El equipo es un equipo típico, igual de bueno para los cuatro elementos: ocho piezas de ese nivel, sin bonus de set, sin Dofus ni mascota. Todos tus puntos de características van al elemento.</p>

<h2>Qué deja fuera</h2>
<ul>
<li>Los turnos siguientes, los combates contra varios objetivos, el alcance y la colocación.</li>
<li>Las resistencias del enemigo. Un objetivo débil a tu segundo elemento basta para darle la vuelta a la tabla.</li>
<li>Tu arma, tus invocaciones, tus curas y tus escudos: aquí solo cuentan los daños de tus hechizos.</li>
<li>El equipo que existe de verdad para un elemento en tu nivel.</li>
</ul>
<p>Tampoco es una clasificación de clases: compara entre sí los elementos de una misma clase, nunca dos clases.</p>

<h2>Prueba tus dos candidatos</h2>
<p><a href="/setup/">Crea un build</a> en cada elemento a tu nivel y luego <a href="/guides/comparing-builds/">compáralos uno al lado del otro</a>. Si piensas jugar los dos a la vez, lee antes <a href="/guides/mono-vs-multi-element/">mono o multielemento</a>. Los <a href="/sharedbuilds/">builds compartidos</a> muestran lo que otros jugadores han elegido para tu clase.</p>
''',
        'modern': '''
<h2>Un hechizo de cada pareja</h2>
<p>Los hechizos van por parejas, y juegas uno de los dos. El turno medido aquí toma el mejor de los dos para cada elemento. Si te quedas con el otro por su efecto, tu diferencia será distinta.</p>
''',
        'touch': '''
<h2>Dofus Touch tiene su propia respuesta</h2>
<p>Dofus Touch equilibra sus clases por su cuenta. Una tabla hecha para Dofus 3 no dice nada de tu clase aquí, aunque los hechizos se llamen igual.</p>
<p>Un caso que la tabla no puede resolver: las curas de un Aniripsa crecen con la Inteligencia. Si juegas para curar, quédate en fuego, digan lo que digan los daños.</p>
''',
        'retro': '''
<h2>En Dofus Retro, el elemento importa más</h2>
<p>A un 10 % o menos en el nivel 200: [[element:close]] de [[element:classes]] clases aquí, [[element:close:dofus3]] de [[element:classes:dofus3]] en Dofus 3. Mira tu clase antes de gastar tus puntos.</p>
<p>Tus características también influyen: en Dofus Retro, lo que cuesta un punto depende de tu clase y de la característica que subes. La tabla tiene en cuenta ese coste.</p>
<p>Un caso que no puede resolver: las curas de un Aniripsa crecen con la Inteligencia. Si juegas para curar, quédate en fuego, digan lo que digan los daños.</p>
''',
    },
    'pt': {
        'title': 'Qual elemento para a minha classe?',
        'desc': 'No [[version]], o segundo elemento fica a 10% ou menos do primeiro em [[element:close]] de [[element:classes]] classes no nível 200. A tabela por classe.',
        'lead': 'Muitas vezes, a resposta honesta é: aquele de que você gosta. Veja a distância real entre os quatro elementos em cada classe, e a partir de quando vale a pena levá-la em conta.',
        'table': '''
<h2>A tabela para o [[version]]</h2>
<p>Para cada classe: em negrito, o elemento que dá o melhor turno naquele nível. Embaixo, o segundo e quanto ele fica atrás.</p>
[[element:table]]
<p>No nível 200, o segundo elemento fica a 10% ou menos do primeiro em [[element:close]] de [[element:classes]] classes. E em [[element:changes]] das [[element:classes]] classes o melhor elemento não é o mesmo nos quatro níveis: uma resposta que vale no nível 50 pode não valer no 200.</p>

<h2>Como ler uma diferença</h2>
<ul>
<li><strong>Até 10%:</strong> jogue com o que você gosta. Os feitiços que você curte e o equipamento que você já tem são motivos melhores para escolher do que esta tabela.</li>
<li><strong>De 11 a 20%:</strong> o primeiro elemento tem uma vantagem real. Escolha outro se você tiver um motivo.</li>
<li><strong>Mais de 20%:</strong> siga a tabela, a não ser que você jogue por algo além do dano.</li>
</ul>
''',
        'measure': '''
<h2>O que foi medido</h2>
<p>Um único turno: o melhor que os feitiços da classe permitem contra um só alvo, com os PA habituais naquele nível. O equipamento é um equipamento típico, igualmente bom para os quatro elementos: oito peças desse nível, sem bônus de conjunto, sem Dofus nem mascote. Todos os seus pontos de atributos vão para o elemento.</p>

<h2>O que fica de fora</h2>
<ul>
<li>Os turnos seguintes, as lutas contra vários alvos, o alcance e o posicionamento.</li>
<li>As resistências do inimigo. Um alvo fraco contra o seu segundo elemento basta para virar a tabela.</li>
<li>A sua arma, as suas invocações, as suas curas e os seus escudos: aqui só conta o dano dos seus feitiços.</li>
<li>O equipamento que existe de verdade para um elemento no seu nível.</li>
</ul>
<p>Também não é um ranking de classes: a tabela compara os elementos de uma mesma classe entre si, nunca duas classes.</p>

<h2>Teste os seus dois candidatos</h2>
<p><a href="/setup/">Crie um build</a> em cada elemento no seu nível e depois <a href="/guides/comparing-builds/">compare os dois lado a lado</a>. Se você pensa em jogar com os dois ao mesmo tempo, leia antes <a href="/guides/mono-vs-multi-element/">mono ou multielemento</a>. Os <a href="/sharedbuilds/">builds compartilhados</a> mostram o que outros jogadores escolheram para a sua classe.</p>
''',
        'modern': '''
<h2>Um feitiço de cada par</h2>
<p>Os feitiços vêm em pares, e você joga com um dos dois. O turno medido aqui usa o melhor dos dois para cada elemento. Se você fica com o outro pelo efeito dele, a sua diferença será outra.</p>
''',
        'touch': '''
<h2>O Dofus Touch tem a sua própria resposta</h2>
<p>O Dofus Touch equilibra as classes por conta própria. Uma tabela feita para o Dofus 3 não diz nada sobre a sua classe aqui, mesmo quando os feitiços têm o mesmo nome.</p>
<p>Um caso que a tabela não resolve: as curas de um Eniripsa crescem com a Inteligência. Se você joga para curar, fique no fogo, diga o que disser a tabela.</p>
''',
        'retro': '''
<h2>No Dofus Retro, o elemento pesa mais</h2>
<p>A 10% ou menos no nível 200: [[element:close]] de [[element:classes]] classes aqui, [[element:close:dofus3]] de [[element:classes:dofus3]] no Dofus 3. Olhe a sua classe antes de gastar os seus pontos.</p>
<p>As suas características também pesam: no Dofus Retro, o custo de um ponto depende da sua classe e da característica que você aumenta. A tabela leva esse custo em conta.</p>
<p>Um caso que ela não resolve: as curas de um Eniripsa crescem com a Inteligência. Se você joga para curar, fique no fogo, diga o que disser a tabela.</p>
''',
    },
    'de': {
        'title': 'Welches Element für meine Klasse?',
        'desc': 'In [[version]] liegt das zweite Element auf Stufe 200 bei [[element:close]] von [[element:classes]] Klassen höchstens 10 % hinter dem ersten. Mit Tabelle.',
        'lead': 'Oft lautet die ehrliche Antwort: das, was dir gefällt. Hier siehst du, wie weit die vier Elemente bei jeder Klasse wirklich auseinanderliegen und ab wann du dich nach dem Abstand richten solltest.',
        'table': '''
<h2>Die Tabelle für [[version]]</h2>
<p>Für jede Klasse: fett das Element mit der besten Runde auf dieser Stufe. Darunter das zweite und wie weit es zurückliegt.</p>
[[element:table]]
<p>Auf Stufe 200 liegt das zweite Element bei [[element:close]] von [[element:classes]] Klassen höchstens 10 % hinter dem ersten. Und bei [[element:changes]] von [[element:classes]] Klassen ist das beste Element nicht auf allen vier Stufen dasselbe: Eine Antwort von Stufe 50 gilt auf Stufe 200 vielleicht nicht mehr.</p>

<h2>So liest du einen Abstand</h2>
<ul>
<li><strong>Bis 10 %:</strong> Spiel, was dir gefällt. Die Zauber, die du magst, und die Ausrüstung, die du schon hast, sind bessere Gründe als diese Tabelle.</li>
<li><strong>Von 11 bis 20 %:</strong> Das erste Element hat einen echten Vorteil. Nimm ein anderes, wenn du einen Grund dafür hast.</li>
<li><strong>Über 20 %:</strong> Halte dich an die Tabelle, außer du spielst für etwas anderes als Schaden.</li>
</ul>
''',
        'measure': '''
<h2>Was gemessen wurde</h2>
<p>Eine einzige Runde: die beste, die die Zauber der Klasse gegen ein einzelnes Ziel erlauben, mit den AP, die man auf dieser Stufe üblicherweise hat. Die Ausrüstung ist typisch und für alle vier Elemente gleich gut: acht Teile dieser Stufe, ohne Set-Bonus, ohne Dofus und ohne Vertrauten. Alle deine Eigenschaftspunkte gehen in das Element.</p>

<h2>Was dabei fehlt</h2>
<ul>
<li>Die folgenden Runden, Kämpfe gegen mehrere Ziele, Reichweite und Position.</li>
<li>Die Resistenzen des Gegners. Ein Ziel, das gegen dein zweites Element schwach ist, reicht schon, um die Tabelle umzudrehen.</li>
<li>Deine Waffe, deine Beschwörungen, deine Heilungen und deine Schilde: Hier zählt nur der Schaden deiner Zauber.</li>
<li>Die Ausrüstung, die es auf deiner Stufe für ein Element wirklich gibt.</li>
</ul>
<p>Es ist auch keine Rangliste der Klassen: Verglichen werden die Elemente einer Klasse untereinander, nie zwei Klassen.</p>

<h2>Probier deine zwei Kandidaten aus</h2>
<p><a href="/setup/">Erstelle einen Build</a> für jedes Element auf deiner Stufe und <a href="/guides/comparing-builds/">vergleiche sie nebeneinander</a>. Wenn du beide zugleich spielen willst, lies vorher <a href="/guides/mono-vs-multi-element/">Mono- oder Multi-Element</a>. Die <a href="/sharedbuilds/">geteilten Builds</a> zeigen, was andere Spieler für deine Klasse gewählt haben.</p>
''',
        'modern': '''
<h2>Ein Zauber aus jedem Paar</h2>
<p>Zauber gibt es paarweise, und du spielst einen von beiden. Die hier gemessene Runde nimmt für jedes Element den besseren. Wenn du den anderen wegen seiner Wirkung behältst, fällt dein Abstand anders aus.</p>
''',
        'touch': '''
<h2>Dofus Touch hat seine eigene Antwort</h2>
<p>Dofus Touch hat seine eigene Klassenbalance. Eine Tabelle für Dofus 3 sagt hier nichts über deine Klasse, auch wenn die Zauber gleich heißen.</p>
<p>Einen Fall kann die Tabelle nicht klären: Die Heilungen eines Eniripsa wachsen mit der Intelligenz. Wenn du zum Heilen spielst, bleib bei Feuer, egal, was die Tabelle sagt.</p>
''',
        'retro': '''
<h2>In Dofus Retro zählt das Element mehr</h2>
<p>Höchstens 10 % Abstand auf Stufe 200: hier [[element:close]] von [[element:classes]] Klassen, in Dofus 3 [[element:close:dofus3]] von [[element:classes:dofus3]]. Schau dir deine Klasse an, bevor du deine Punkte ausgibst.</p>
<p>Auch deine Eigenschaften spielen mit: In Dofus Retro hängen die Kosten eines Punktes von deiner Klasse und von der Eigenschaft ab, die du steigerst. Die Tabelle berücksichtigt diese Kosten.</p>
<p>Einen Fall kann sie nicht klären: Die Heilungen eines Eniripsa wachsen mit der Intelligenz. Wenn du zum Heilen spielst, bleib bei Feuer, egal, was die Tabelle sagt.</p>
''',
    },
}


def _bound(text, language):
    """French marks and the percent sign stay on the line of the word before them."""
    if language == 'fr':
        text = re.sub(r' (?=[:;?!»%])|(?<=«) ', '\xa0', text)
    return text.replace(' %', '\xa0%') if language in ('de', 'es') else text


def by_group(texts, order):
    """{group: {language: guide block}}, each body made of the named passages in order."""
    return {group: {language: {
        'title': text['title'], 'desc': text['desc'], 'lead': _bound(text['lead'], language),
        'body': _bound(''.join(text[group if part == 'own' else part] for part in order),
                       language).replace('\xa0', '&nbsp;')}
        for language, text in texts.items()} for group in ('modern', 'touch', 'retro')}


ELEMENT_GUIDE = {
    'published': '2026-12-23',
    'version_groups': {'retro': 'retro', 'touch': 'touch'},
    'i18n_by_group': by_group(_TEXT, ('table', 'own', 'measure')),
}
