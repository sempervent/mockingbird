# Ansible

Use an explicit inventory and limit:

```bash
ansible-playbook -i deploy/ansible/inventory.example.ini \
  deploy/ansible/mockingbird.yml --limit mockingbird --check
```

This playbook provisions only the Mockingbird host. It does not configure
Bertha, Wilson, pi-ai, or other Gamehendge machines.

Check mode is supported for the package, user, directory, and unit tasks.
Do not run this playbook against production without operator authorization.
