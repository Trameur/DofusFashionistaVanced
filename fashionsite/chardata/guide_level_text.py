# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The texts of the guide 'What to wear at each level', one body per version group."""
from chardata.guide_element_text import by_group

_TEXT = {
    'en': {
        'title': 'What to wear at each level',
        'desc': 'How many sets [[version]] has at each stage, how many you can craft in full, and where AP and MP come from. Counted in the item list of the game.',
        'lead': 'You will find no best set here: that depends on your class, your element and your budget. But what the game offers at each stage can be counted, and it tells you where to look.',
        'sets': '''
<h2>Sets, stage by stage</h2>
<p>Every set of at least three pieces, placed at the level of its highest-level piece: from that level on, you can wear all of it. Counted on [[version]].</p>
[[levels:sets-table]]
<p>"Craftable in full" means that every piece has a recipe. For the other sets, at least one piece has to come from somewhere else.</p>
<p>You do not need the whole set: the first bonus comes with the second piece. See <a href="/guides/set-bonuses/">how set bonuses add up</a>.</p>

<h2>Where AP and MP come from</h2>
<p>Mostly from two slots: the amulet for AP, the boots for MP. The table counts the pieces that give at least one.</p>
[[levels:points-table]]
<p>Pets and mounts stand apart: they share one slot. Most of those that give AP or MP are in the 50-99 row: mixed with the rest, they would only inflate it.</p>
''',
        'use': '''
<h2>Find yours</h2>
<p><a href="/setup/">Create a build</a> at your exact level: only pieces you can wear are used, and you can forbid the ones you cannot afford. If kamas are the problem, read <a href="/guides/building-on-a-budget/">building on a budget</a>; to get the pieces, <a href="/guides/gearing-up/">how to get the gear</a>. The <a href="/encyclopedia/sets/">list of sets</a> shows the bonuses of each one.</p>
''',
        'modern': '''
<h2>What changes at each stage</h2>
<ul>
<li><strong>1 to 49:</strong> [[levels:sets:1]] sets, [[levels:bonus:1]] with AP or MP in their bonus. You will replace everything soon: two or three pieces of an easy set are enough.</li>
<li><strong>50 to 99:</strong> with [[levels:amulets:50]] AP amulets and [[levels:boots:50]] MP boots, those two slots finally give you a choice.</li>
<li><strong>100 to 149:</strong> at level 100, your character gains 1 AP on its own. In sets too, AP or MP in the bonus becomes the norm ([[levels:bonus:100]] out of [[levels:sets:100]]).</li>
<li><strong>150 to 199:</strong> the widest choice of the game, with [[levels:sets:150]] sets. A good time to mix two or three of them.</li>
<li><strong>200:</strong> [[levels:sets:200]] sets can be worn in full from here on. Nothing asks for more: this is the gear you keep, and the one worth spending on.</li>
</ul>
''',
        'touch': '''
<h2>What changes at each stage</h2>
<ul>
<li><strong>1 to 49:</strong> only [[levels:craftable:1]] of the [[levels:sets:1]] sets can be crafted in full. Before you start one, check that you can get the missing pieces.</li>
<li><strong>50 to 99:</strong> with [[levels:amulets:50]] AP amulets and [[levels:boots:50]] MP boots, those two slots finally give you a choice. At level 60 comes your first mount.</li>
<li><strong>100 to 149:</strong> at level 100, your character gains 1 AP on its own. There are fewer sets at this stage, but AP or MP in the bonus becomes the norm ([[levels:bonus:100]] out of [[levels:sets:100]]).</li>
<li><strong>150 to 199:</strong> the widest choice of the game, with [[levels:sets:150]] sets. A good time to mix two or three of them.</li>
<li><strong>200:</strong> [[levels:sets:200]] sets can be worn in full from here on. That is fewer new sets than in the stage before. Do not drop a good level 190 piece just because it is not level 200.</li>
</ul>
''',
        'retro': '''
<h2>What changes at each stage</h2>
<ul>
<li><strong>1 to 49:</strong> the stage with the most sets, [[levels:sets:1]], but only [[levels:craftable:1]] can be crafted in full. Before you start one, check that you can get the missing pieces.</li>
<li><strong>50 to 99:</strong> with [[levels:amulets:50]] AP amulets and [[levels:boots:50]] MP boots, those two slots finally give you a choice. At level 60 comes your first mount.</li>
<li><strong>100 to 149:</strong> at level 100, your character gains 1 AP on its own. Choice gets thin: [[levels:sets:100]] sets. A level 90 set can stay on for a long time.</li>
<li><strong>150 to 199:</strong> the last sets of the game, [[levels:sets:150]] in all, with [[levels:amulets:150]] AP amulets and [[levels:boots:150]] MP boots.</li>
<li><strong>200:</strong> no set waits for you here. You keep the gear of the stage before, so what is left to improve is <a href="/guides/forgemagie-planning/">forgemagie</a> and <a href="/guides/scrolls-and-characteristics/">scrolls</a>.</li>
</ul>
''',
        'worn': 'What shared builds wear most',
        'worn_note': 'Counted on the builds shared on this site for each stage, without pets, Dofus and trophies. Most worn does not mean best for you.',
    },
    'fr': {
        'title': 'Quel stuff à chaque niveau ?',
        'desc': "Combien de panoplies [[version]] propose à chaque étape, combien se craftent en entier, et d'où viennent les PA et les PM. Compté dans les objets du jeu.",
        'lead': "Tu ne trouveras pas ici la meilleure panoplie : elle dépend de ta classe, de ton élément et de ton budget. Mais ce que le jeu propose à chaque étape se compte, et ça dit déjà où chercher.",
        'sets': '''
<h2>Les panoplies, étape par étape</h2>
<p>Toutes les panoplies d'au moins trois pièces, classées au niveau de leur pièce de plus haut niveau : à partir de ce niveau, tu peux tout porter. Compté sur [[version]].</p>
[[levels:sets-table]]
<p>« Craftables en entier » veut dire que chaque pièce a une recette. Pour les autres, au moins une pièce doit venir d'ailleurs.</p>
<p>Pas besoin de la panoplie complète : le premier bonus arrive dès la deuxième pièce. Regarde <a href="/guides/set-bonuses/">comment les bonus de panoplie s'additionnent</a>.</p>

<h2>D'où viennent les PA et les PM</h2>
<p>Surtout de deux emplacements : l'amulette pour les PA, les bottes pour les PM. Le tableau compte les pièces qui en donnent au moins un.</p>
[[levels:points-table]]
<p>Les familiers et les montures sont comptés à part : ils se partagent un seul emplacement. La plupart de ceux qui donnent des PA ou des PM sont dans la ligne 50-99 : mélangés au reste, ils ne feraient que la gonfler.</p>
''',
        'use': '''
<h2>Trouve le tien</h2>
<p><a href="/setup/">Crée un build</a> à ton niveau exact : seules les pièces que tu peux porter sont utilisées, et tu peux interdire celles que tu ne peux pas te payer. Si ce sont les kamas qui coincent, lis <a href="/guides/building-on-a-budget/">faire un build avec un petit budget</a> ; pour obtenir les pièces, <a href="/guides/gearing-up/">comment avoir le stuff</a>. La <a href="/encyclopedia/sets/">liste des panoplies</a> montre les bonus de chacune.</p>
''',
        'modern': '''
<h2>Ce qui change à chaque étape</h2>
<ul>
<li><strong>De 1 à 49 :</strong> [[levels:sets:1]] panoplies, dont [[levels:bonus:1]] avec des PA ou des PM dans leur bonus. Tu vas vite tout remplacer : deux ou trois pièces d'une panoplie facile à avoir suffisent.</li>
<li><strong>De 50 à 99 :</strong> avec [[levels:amulets:50]] amulettes PA et [[levels:boots:50]] bottes PM, ces deux emplacements te laissent enfin le choix.</li>
<li><strong>De 100 à 149 :</strong> au niveau 100, ton personnage gagne 1 PA tout seul. Côté panoplies, les PA ou les PM dans le bonus deviennent la norme ([[levels:bonus:100]] sur [[levels:sets:100]]).</li>
<li><strong>De 150 à 199 :</strong> le plus grand choix du jeu, avec [[levels:sets:150]] panoplies. C'est le bon moment pour en mélanger deux ou trois.</li>
<li><strong>200 :</strong> [[levels:sets:200]] panoplies se portent en entier à partir d'ici. Rien ne demande plus haut : c'est le stuff que tu gardes, et celui qui mérite tes kamas.</li>
</ul>
''',
        'touch': '''
<h2>Ce qui change à chaque étape</h2>
<ul>
<li><strong>De 1 à 49 :</strong> seulement [[levels:craftable:1]] panoplies sur [[levels:sets:1]] se craftent en entier. Avant d'en commencer une, vérifie que tu peux avoir les pièces qui manquent.</li>
<li><strong>De 50 à 99 :</strong> avec [[levels:amulets:50]] amulettes PA et [[levels:boots:50]] bottes PM, ces deux emplacements te laissent enfin le choix. Au niveau 60 arrive ta première monture.</li>
<li><strong>De 100 à 149 :</strong> au niveau 100, ton personnage gagne 1 PA tout seul. Il y a moins de panoplies à cette étape, mais les PA ou les PM dans le bonus deviennent la norme ([[levels:bonus:100]] sur [[levels:sets:100]]).</li>
<li><strong>De 150 à 199 :</strong> le plus grand choix du jeu, avec [[levels:sets:150]] panoplies. C'est le bon moment pour en mélanger deux ou trois.</li>
<li><strong>200 :</strong> [[levels:sets:200]] panoplies se portent en entier à partir d'ici. C'est moins de nouvelles panoplies qu'à l'étape d'avant. Ne lâche pas une bonne pièce de niveau 190 juste parce qu'elle n'est pas de niveau 200.</li>
</ul>
''',
        'retro': '''
<h2>Ce qui change à chaque étape</h2>
<ul>
<li><strong>De 1 à 49 :</strong> l'étape qui a le plus de panoplies, [[levels:sets:1]], mais seulement [[levels:craftable:1]] se craftent en entier. Avant d'en commencer une, vérifie que tu peux avoir les pièces qui manquent.</li>
<li><strong>De 50 à 99 :</strong> avec [[levels:amulets:50]] amulettes PA et [[levels:boots:50]] bottes PM, ces deux emplacements te laissent enfin le choix. Au niveau 60 arrive ta première monture.</li>
<li><strong>De 100 à 149 :</strong> au niveau 100, ton personnage gagne 1 PA tout seul. Le choix se réduit : [[levels:sets:100]] panoplies. Une panoplie de niveau 90 peut te servir longtemps.</li>
<li><strong>De 150 à 199 :</strong> les dernières panoplies du jeu, [[levels:sets:150]] en tout, avec [[levels:amulets:150]] amulettes PA et [[levels:boots:150]] bottes PM.</li>
<li><strong>200 :</strong> aucune panoplie ne t'attend ici. Tu gardes le stuff de l'étape d'avant : ce qui reste à améliorer, c'est la <a href="/guides/forgemagie-planning/">forgemagie</a> et les <a href="/guides/scrolls-and-characteristics/">parchemins</a>.</li>
</ul>
''',
        'worn': 'Ce que les builds partagés portent le plus',
        'worn_note': "Compté sur les builds partagés sur ce site à chaque étape, sans les familiers, les Dofus ni les trophées. Le plus porté n'est pas forcément le meilleur pour toi.",
    },
    'es': {
        'title': '¿Qué equipo llevar en cada nivel?',
        'desc': 'Cuántos sets tiene [[version]] en cada etapa, cuántos se pueden fabricar por completo y de dónde salen los PA y los PM. Contado en los objetos del juego.',
        'lead': 'Aquí no encontrarás el mejor set: depende de tu clase, de tu elemento y de tu presupuesto. Pero lo que el juego ofrece en cada etapa se puede contar, y eso ya te dice dónde buscar.',
        'sets': '''
<h2>Los sets, etapa por etapa</h2>
<p>Todos los sets de tres piezas o más, colocados en el nivel de su pieza de mayor nivel: a partir de ese nivel, puedes llevar el set entero. Contado en [[version]].</p>
[[levels:sets-table]]
<p>«Fabricables por completo» quiere decir que cada pieza tiene una receta. En los demás, al menos una pieza tiene que salir de otro sitio.</p>
<p>No necesitas el set entero: el primer bonus llega con la segunda pieza. Mira <a href="/guides/set-bonuses/">cómo se suman los bonus de set</a>.</p>

<h2>De dónde salen los PA y los PM</h2>
<p>Sobre todo de dos ranuras: el amuleto para los PA y las botas para los PM. La tabla cuenta las piezas que dan al menos uno.</p>
[[levels:points-table]]
<p>Las mascotas y las monturas van aparte: comparten una sola ranura. La mayoría de las que dan PA o PM están en la fila 50-99: mezcladas con el resto, solo la inflarían.</p>
''',
        'use': '''
<h2>Encuentra el tuyo</h2>
<p><a href="/setup/">Crea un build</a> a tu nivel exacto: solo se usan piezas que puedes llevar, y puedes prohibir las que no te puedes permitir. Si el problema son los kamas, lee <a href="/guides/building-on-a-budget/">cómo hacer un build con poco presupuesto</a>; para conseguir las piezas, <a href="/guides/gearing-up/">cómo conseguir el equipo</a>. La <a href="/encyclopedia/sets/">lista de sets</a> muestra los bonus de cada uno.</p>
''',
        'modern': '''
<h2>Qué cambia en cada etapa</h2>
<ul>
<li><strong>Del 1 al 49:</strong> [[levels:sets:1]] sets, [[levels:bonus:1]] de ellos con PA o PM en el bonus. Pronto lo cambiarás todo: bastan dos o tres piezas de un set fácil de conseguir.</li>
<li><strong>Del 50 al 99:</strong> con [[levels:amulets:50]] amuletos con PA y [[levels:boots:50]] botas con PM, esas dos ranuras por fin te dejan elegir.</li>
<li><strong>Del 100 al 149:</strong> en el nivel 100, tu personaje gana 1 PA por sí solo. En los sets, tener PA o PM en el bonus pasa a ser lo normal ([[levels:bonus:100]] de [[levels:sets:100]]).</li>
<li><strong>Del 150 al 199:</strong> la mayor variedad del juego, con [[levels:sets:150]] sets. Buen momento para combinar dos o tres.</li>
<li><strong>200:</strong> [[levels:sets:200]] sets se pueden llevar enteros a partir de aquí. Nada pide más nivel: es el equipo que te quedas y en el que merece la pena gastar.</li>
</ul>
''',
        'touch': '''
<h2>Qué cambia en cada etapa</h2>
<ul>
<li><strong>Del 1 al 49:</strong> solo [[levels:craftable:1]] de los [[levels:sets:1]] sets se pueden fabricar por completo. Antes de empezar uno, comprueba que puedes conseguir las piezas que faltan.</li>
<li><strong>Del 50 al 99:</strong> con [[levels:amulets:50]] amuletos con PA y [[levels:boots:50]] botas con PM, esas dos ranuras por fin te dejan elegir. En el nivel 60 llega tu primera montura.</li>
<li><strong>Del 100 al 149:</strong> en el nivel 100, tu personaje gana 1 PA por sí solo. En esta etapa hay menos sets, pero tener PA o PM en el bonus pasa a ser lo normal ([[levels:bonus:100]] de [[levels:sets:100]]).</li>
<li><strong>Del 150 al 199:</strong> la mayor variedad del juego, con [[levels:sets:150]] sets. Buen momento para combinar dos o tres.</li>
<li><strong>200:</strong> [[levels:sets:200]] sets se pueden llevar enteros a partir de aquí. Son menos sets nuevos que en la etapa anterior. No sueltes una buena pieza de nivel 190 solo porque no es de nivel 200.</li>
</ul>
''',
        'retro': '''
<h2>Qué cambia en cada etapa</h2>
<ul>
<li><strong>Del 1 al 49:</strong> la etapa con más sets, [[levels:sets:1]], pero solo [[levels:craftable:1]] se pueden fabricar por completo. Antes de empezar uno, comprueba que puedes conseguir las piezas que faltan.</li>
<li><strong>Del 50 al 99:</strong> con [[levels:amulets:50]] amuletos con PA y [[levels:boots:50]] botas con PM, esas dos ranuras por fin te dejan elegir. En el nivel 60 llega tu primera montura.</li>
<li><strong>Del 100 al 149:</strong> en el nivel 100, tu personaje gana 1 PA por sí solo. Hay menos donde elegir: [[levels:sets:100]] sets. Un set de nivel 90 puede servirte mucho tiempo.</li>
<li><strong>Del 150 al 199:</strong> los últimos sets del juego, [[levels:sets:150]] en total, con [[levels:amulets:150]] amuletos con PA y [[levels:boots:150]] botas con PM.</li>
<li><strong>200:</strong> aquí no te espera ningún set. Te quedas con el equipo de la etapa anterior, así que lo que queda por mejorar es la <a href="/guides/forgemagie-planning/">forjamagia</a> y los <a href="/guides/scrolls-and-characteristics/">pergaminos</a>.</li>
</ul>
''',
        'worn': 'Lo que más llevan los builds compartidos',
        'worn_note': 'Contado en los builds compartidos en este sitio en cada etapa, sin mascotas, Dofus ni trofeos. Lo más usado no es necesariamente lo mejor para ti.',
    },
    'pt': {
        'title': 'O que usar em cada nível?',
        'desc': 'Quantos conjuntos o [[version]] tem em cada etapa, quantos dá para fabricar por inteiro e de onde vêm os PA e os PM. Contado nos itens do jogo.',
        'lead': 'Você não vai achar aqui o melhor conjunto: ele depende da sua classe, do seu elemento e do seu orçamento. Mas dá para contar o que o jogo oferece em cada etapa, e isso já mostra onde procurar.',
        'sets': '''
<h2>Os conjuntos, etapa por etapa</h2>
<p>Todos os conjuntos de três peças ou mais, colocados no nível da sua peça de maior nível: a partir desse nível, você pode usar o conjunto todo. Contado no [[version]].</p>
[[levels:sets-table]]
<p>"Fabricáveis por inteiro" quer dizer que cada peça tem uma receita. Nos outros, pelo menos uma peça precisa vir de outro lugar.</p>
<p>Você não precisa do conjunto completo: o primeiro bônus chega com a segunda peça. Veja <a href="/guides/set-bonuses/">como os bônus de conjunto se somam</a>.</p>

<h2>De onde vêm os PA e os PM</h2>
<p>Principalmente de dois espaços: o amuleto para os PA, as botas para os PM. A tabela conta as peças que dão pelo menos um.</p>
[[levels:points-table]]
<p>As mascotes e as montarias ficam à parte: dividem um só espaço. A maioria das que dão PA ou PM está na linha 50-99: misturadas com o resto, elas só a inflariam.</p>
''',
        'use': '''
<h2>Encontre o seu</h2>
<p><a href="/setup/">Crie um build</a> no seu nível exato: só entram peças que você pode usar, e você pode proibir as que não cabem no seu bolso. Se o problema são os kamas, leia <a href="/guides/building-on-a-budget/">como montar um build com pouco orçamento</a>; para conseguir as peças, <a href="/guides/gearing-up/">como conseguir o equipamento</a>. A <a href="/encyclopedia/sets/">lista de conjuntos</a> mostra os bônus de cada um.</p>
''',
        'modern': '''
<h2>O que muda em cada etapa</h2>
<ul>
<li><strong>Do 1 ao 49:</strong> [[levels:sets:1]] conjuntos, [[levels:bonus:1]] deles com PA ou PM no bônus. Logo você vai trocar tudo: duas ou três peças de um conjunto fácil de conseguir bastam.</li>
<li><strong>Do 50 ao 99:</strong> com [[levels:amulets:50]] amuletos com PA e [[levels:boots:50]] botas com PM, esses dois espaços enfim deixam você escolher.</li>
<li><strong>Do 100 ao 149:</strong> no nível 100, o seu personagem ganha 1 PA sozinho. Têm PA ou PM no bônus [[levels:bonus:100]] de [[levels:sets:100]] conjuntos.</li>
<li><strong>Do 150 ao 199:</strong> a maior variedade do jogo, com [[levels:sets:150]] conjuntos. Bom momento para misturar dois ou três.</li>
<li><strong>200:</strong> [[levels:sets:200]] conjuntos podem ser usados por inteiro a partir daqui. Não há nível acima deste: é o equipamento que você vai manter, e no qual vale a pena gastar.</li>
</ul>
''',
        'touch': '''
<h2>O que muda em cada etapa</h2>
<ul>
<li><strong>Do 1 ao 49:</strong> só [[levels:craftable:1]] dos [[levels:sets:1]] conjuntos podem ser fabricados por inteiro. Antes de começar um, confira se você consegue as peças que faltam.</li>
<li><strong>Do 50 ao 99:</strong> com [[levels:amulets:50]] amuletos com PA e [[levels:boots:50]] botas com PM, esses dois espaços enfim deixam você escolher. No nível 60 chega a sua primeira montaria.</li>
<li><strong>Do 100 ao 149:</strong> no nível 100, o seu personagem ganha 1 PA sozinho. Nesta etapa há menos conjuntos, mas têm PA ou PM no bônus [[levels:bonus:100]] de [[levels:sets:100]].</li>
<li><strong>Do 150 ao 199:</strong> a maior variedade do jogo, com [[levels:sets:150]] conjuntos. Bom momento para misturar dois ou três.</li>
<li><strong>200:</strong> [[levels:sets:200]] conjuntos podem ser usados por inteiro a partir daqui. São menos conjuntos novos do que na etapa anterior. Não largue uma boa peça de nível 190 só porque ela não é de nível 200.</li>
</ul>
''',
        'retro': '''
<h2>O que muda em cada etapa</h2>
<ul>
<li><strong>Do 1 ao 49:</strong> a etapa com mais conjuntos, [[levels:sets:1]], mas só [[levels:craftable:1]] podem ser fabricados por inteiro. Antes de começar um, confira se você consegue as peças que faltam.</li>
<li><strong>Do 50 ao 99:</strong> com [[levels:amulets:50]] amuletos com PA e [[levels:boots:50]] botas com PM, esses dois espaços enfim deixam você escolher. No nível 60 chega a sua primeira montaria.</li>
<li><strong>Do 100 ao 149:</strong> no nível 100, o seu personagem ganha 1 PA sozinho. A escolha diminui: [[levels:sets:100]] conjuntos. Um conjunto de nível 90 pode servir por muito tempo.</li>
<li><strong>Do 150 ao 199:</strong> os últimos conjuntos do jogo, [[levels:sets:150]] ao todo, com [[levels:amulets:150]] amuletos com PA e [[levels:boots:150]] botas com PM.</li>
<li><strong>200:</strong> nenhum conjunto espera por você aqui. Você fica com o equipamento da etapa anterior, então o que resta melhorar é a <a href="/guides/forgemagie-planning/">forjamagia</a> e os <a href="/guides/scrolls-and-characteristics/">pergaminhos</a>.</li>
</ul>
''',
        'worn': 'O que os builds compartilhados mais usam',
        'worn_note': 'Contado nos builds compartilhados neste site em cada etapa, sem mascotes, Dofus nem troféus. O mais usado não é necessariamente o melhor para você.',
    },
    'de': {
        'title': 'Welche Ausrüstung auf welcher Stufe?',
        'desc': 'Wie viele Sets es in [[version]] je Stufenbereich gibt, wie viele sich ganz herstellen lassen und woher AP und BP kommen. Gezählt in den Itemdaten.',
        'lead': 'Das beste Set findest du hier nicht: Es hängt von deiner Klasse, deinem Element und deinem Budget ab. Aber was das Spiel in jedem Stufenbereich anbietet, lässt sich zählen, und das zeigt dir schon, wo du suchen solltest.',
        'sets': '''
<h2>Die Sets, Bereich für Bereich</h2>
<p>Alle Sets mit mindestens drei Teilen, eingeordnet nach dem Teil mit der höchsten Stufe: Ab dieser Stufe kannst du das ganze Set tragen. Gezählt in [[version]].</p>
[[levels:sets-table]]
<p>„Ganz herstellbar“ heißt, dass jedes Teil ein Rezept hat. Bei den anderen Sets muss mindestens ein Teil von woanders kommen.</p>
<p>Du brauchst nicht das ganze Set: Den ersten Bonus gibt es ab dem zweiten Teil. Lies, <a href="/guides/set-bonuses/">wie sich Set-Boni addieren</a>.</p>

<h2>Woher AP und BP kommen</h2>
<p>Vor allem aus zwei Plätzen: AP vom Amulett, BP von den Stiefeln. Die Tabelle zählt die Teile, die mindestens einen Punkt geben.</p>
[[levels:points-table]]
<p>Vertraute und Reittiere sind extra gezählt: Sie teilen sich einen Platz. Die meisten, die AP oder BP geben, stehen in der Zeile 50-99: Zusammen mit dem Rest würden sie diese nur aufblähen.</p>
''',
        'use': '''
<h2>Finde deine Ausrüstung</h2>
<p><a href="/setup/">Erstelle einen Build</a> auf deiner genauen Stufe: Es werden nur Teile verwendet, die du tragen kannst, und du kannst verbieten, was du dir nicht leisten kannst. Wenn es an den Kamas hängt, lies <a href="/guides/building-on-a-budget/">Builds mit kleinem Budget</a>; wie du an die Teile kommst, steht in <a href="/guides/gearing-up/">So bekommst du die Ausrüstung</a>. Die <a href="/encyclopedia/sets/">Liste der Sets</a> zeigt die Boni jedes Sets.</p>
''',
        'modern': '''
<h2>Was sich in jedem Bereich ändert</h2>
<ul>
<li><strong>1 bis 49:</strong> [[levels:sets:1]] Sets, davon [[levels:bonus:1]] mit AP oder BP im Bonus. Bald tauschst du alles aus: Zwei oder drei Teile eines leicht erhältlichen Sets reichen.</li>
<li><strong>50 bis 99:</strong> Mit [[levels:amulets:50]] AP-Amuletten und [[levels:boots:50]] BP-Stiefeln hast du auf diesen beiden Plätzen endlich die Wahl.</li>
<li><strong>100 bis 149:</strong> Auf Stufe 100 bekommt dein Charakter von selbst 1 AP. AP oder BP im Bonus haben hier [[levels:bonus:100]] von [[levels:sets:100]] Sets.</li>
<li><strong>150 bis 199:</strong> Die größte Auswahl im Spiel, mit [[levels:sets:150]] Sets. Ein guter Zeitpunkt, um zwei oder drei davon zu mischen.</li>
<li><strong>200:</strong> [[levels:sets:200]] Sets kannst du ab hier ganz tragen. Höher geht es nicht: Diese Ausrüstung behältst du, und für sie lohnt es sich, Kamas auszugeben.</li>
</ul>
''',
        'touch': '''
<h2>Was sich in jedem Bereich ändert</h2>
<ul>
<li><strong>1 bis 49:</strong> Nur [[levels:craftable:1]] der [[levels:sets:1]] Sets lassen sich ganz herstellen. Bevor du eines anfängst, prüf, ob du an die fehlenden Teile kommst.</li>
<li><strong>50 bis 99:</strong> Mit [[levels:amulets:50]] AP-Amuletten und [[levels:boots:50]] BP-Stiefeln hast du auf diesen beiden Plätzen endlich die Wahl. Auf Stufe 60 kommt dein erstes Reittier.</li>
<li><strong>100 bis 149:</strong> Auf Stufe 100 bekommt dein Charakter von selbst 1 AP. In diesem Bereich gibt es weniger Sets, aber AP oder BP im Bonus haben [[levels:bonus:100]] von [[levels:sets:100]].</li>
<li><strong>150 bis 199:</strong> Die größte Auswahl im Spiel, mit [[levels:sets:150]] Sets. Ein guter Zeitpunkt, um zwei oder drei davon zu mischen.</li>
<li><strong>200:</strong> [[levels:sets:200]] Sets kannst du ab hier ganz tragen. Das sind weniger neue Sets als im Bereich davor. Leg ein gutes Teil der Stufe 190 nicht ab, nur weil es nicht Stufe 200 hat.</li>
</ul>
''',
        'retro': '''
<h2>Was sich in jedem Bereich ändert</h2>
<ul>
<li><strong>1 bis 49:</strong> Der Bereich mit den meisten Sets, [[levels:sets:1]], aber nur [[levels:craftable:1]] lassen sich ganz herstellen. Bevor du eines anfängst, prüf, ob du an die fehlenden Teile kommst.</li>
<li><strong>50 bis 99:</strong> Mit [[levels:amulets:50]] AP-Amuletten und [[levels:boots:50]] BP-Stiefeln hast du auf diesen beiden Plätzen endlich die Wahl. Auf Stufe 60 kommt dein erstes Reittier.</li>
<li><strong>100 bis 149:</strong> Auf Stufe 100 bekommt dein Charakter von selbst 1 AP. Die Auswahl wird kleiner: [[levels:sets:100]] Sets. Ein Set der Stufe 90 kann dir lange dienen.</li>
<li><strong>150 bis 199:</strong> Die letzten Sets des Spiels, insgesamt [[levels:sets:150]], mit [[levels:amulets:150]] AP-Amuletten und [[levels:boots:150]] BP-Stiefeln.</li>
<li><strong>200:</strong> Hier wartet kein Set auf dich. Du behältst die Ausrüstung aus dem Bereich davor. Verbessern kannst du dann noch mit <a href="/guides/forgemagie-planning/">Schmiedmagie</a> und <a href="/guides/scrolls-and-characteristics/">Schriftrollen</a>.</li>
</ul>
''',
        'worn': 'Was geteilte Builds am häufigsten tragen',
        'worn_note': 'Gezählt in den Builds, die auf dieser Seite für jeden Bereich geteilt wurden, ohne Vertraute, Dofus und Trophäen. Am häufigsten getragen heißt nicht, dass es für dich am besten ist.',
    },
}

LEVEL_GUIDE = {
    'published': '2026-12-23',
    'version_groups': {'retro': 'retro', 'touch': 'touch'},
    'i18n_by_group': by_group(_TEXT, ('sets', 'own', 'use')),
}


def worn_words(language):
    """(title, note) of the block on what shared builds wear."""
    return _TEXT[language]['worn'], _TEXT[language]['worn_note']
