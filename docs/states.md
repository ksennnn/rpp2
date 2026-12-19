# Модель состояний договора

| Код | Состояние | Описание |
|---|---|---|
| draft | Черновик | Инициатор заполняет карточку договора. |
| submitted | Отправлен | Договор зарегистрирован и ожидает запуска проверки. |
| legal_review | Юридическая проверка | Юрист проверяет правовые условия и формулировки. |
| finance_review | Финансовая проверка | Финансовый отдел проверяет сумму и финансовые условия. |
| counterparty_review | У контрагента | Контрагент рассматривает согласованную редакцию. |
| revision | На доработке | Инициатор исправляет замечания и повторно отправляет договор. |
| approved | Согласован | Все необходимые участники подтвердили договор. |
| rejected | Отклонён | Один из согласующих отклонил договор. |
| expired | Закрыт по сроку | Срок ответа контрагента истёк. |
| cancelled | Отменён | Инициатор отменил процесс. |

## Таблица переходов

| Текущее состояние | Действие | Роль | Условие | Новое состояние |
|---|---|---|---|---|
| draft | submit | initiator | Карточка заполнена | submitted |
| draft | cancel | initiator | Отмена инициатором | cancelled |
| submitted | start_review | system | Регистрация завершена | parallel_review |
| submitted | cancel | initiator | До начала проверки | cancelled |
| parallel_review | legal_approve | lawyer | Для суммы > 1 млн требуется заключение; финансовая ветвь ещё не завершена | parallel_review / counterparty_review после обеих проверок |
| parallel_review | request_revision | lawyer или finance | Есть комментарий с замечаниями | revision |
| parallel_review | reject | lawyer или finance | Договор неприемлем | rejected |
| parallel_review | finance_approve | finance | Для суммы > 5 млн требуется обоснование; юридическая ветвь ещё не завершена | parallel_review / counterparty_review после обеих проверок |
| finance_review | request_revision | finance | Есть комментарий | revision |
| finance_review | reject | finance | Финансовые условия неприемлемы | rejected |
| counterparty_review | counterparty_accept | counterparty | Контрагент согласен | approved |
| counterparty_review | counterparty_reject | counterparty | Контрагент не согласен | rejected |
| counterparty_review | request_revision | counterparty | Есть комментарий | revision |
| counterparty_review | expire | system | Срок ответа истёк | expired |
| revision | resubmit | initiator | Замечания исправлены | parallel_review |
| revision | cancel | initiator | Инициатор прекращает процесс | cancelled |

Действие `cancel` доступно из нескольких состояний. Возврат `revision → legal_review` обеспечивает повторный цикл проверки. Все конечные состояния не имеют исходящих переходов.

## Параллельная проверка

В учебной реализации юридическая и финансовая проверки отражены полями `legal_ok`, `finance_ok` и комментариями. После `start_review` договор получает статус `parallel_review`. Юрист и финансовый отдел независимо выполняют `legal_approve` и `finance_approve`; каждое действие фиксирует свой результат. Статус меняется на `counterparty_review` только после успешного завершения обеих ветвей.
