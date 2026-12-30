# Shopping lists

Local shopping lists work without external accounts or internet connectivity.

## Data

Each item stores name, quantity, unit, category, optional store, completion
state, and creation timestamp. Multiple named lists are supported.

## Capabilities

- `shopping.list`
- `shopping.add`
- `shopping.update`
- `shopping.complete`
- `shopping.remove`
- `shopping.show`

Adding an item that is already open on the same list updates quantity instead
of creating a duplicate.

## Voice examples

```text
Show the shopping list.
Add coffee to the Costco shopping list.
Add olive oil.
Remove the rice.
```

After the shopping list is shown, follow-up add and remove commands use the
selected list when context is unambiguous. Context expires and is never treated
as authorization.

## Persistence

Lists survive application restart because they are stored in SQLite.
