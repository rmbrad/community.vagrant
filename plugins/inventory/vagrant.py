import os

from ansible.plugins.inventory import BaseInventoryPlugin, Constructable
from ansible.errors import AnsibleError

try:
    import vagrant
except ImportError:
    HAS_PYVAGRANT = False
else:
    HAS_PYVAGRANT = True

DOCUMENTATION = r"""
name: vagrant
extends_documentation_fragment:
    - constructed
short_description: Vagrant inventory source
author:
    - rmbrad
description:
    - Get inventory hosts from Vagrant.
options:
    plugin:
        description: token that ensures this is a source file for the 'vagrant' plugin.
        required: True
        choices: ['vagrant', 'community.vagrant.vagrant']
    vagrant_dir:
        description: Directory containing Vagrantfile
        type: string
        default: ./Vagrantfile
"""

EXAMPLES = r"""
plugin: vagrant
vagrant_dir: ${MOLECULE_SCENARIO_DIRECTORY}
groups:
    molecule: true
"""


class InventoryModule(BaseInventoryPlugin, Constructable):
    NAME = "vagrant"

    def verify_file(self, path):
        valid = False
        if super(InventoryModule, self).verify_file(path):
            if path.endswith(("yml", "yaml")):
                valid = True
        return valid

    def parse(self, inventory, loader, path, cache=True):
        super(InventoryModule, self).parse(inventory,
                                           loader,
                                           path,
                                           cache=cache)
        config_data = self._read_config_data(path)
        self._consume_options(config_data)

        if vagrant.get_vagrant_executable() is None:
            raise AnsibleError(
                "The vagrant inventory plugin requires vagrant to be installed"
            )
        if not HAS_PYVAGRANT:
            raise AnsibleError(
                "The vagrant inventory plugin requires python-vagrant to be installed"
            )

        vagrant_dir = self.get_option("vagrant_dir")
        if vagrant_dir is None:
            raise AnsibleError(
                "The vagrant inventory plugin requires vagrant_dir to be set"
            )
        if self.templar:
            vagrant_dir = self.templar.template(vagrant_dir)
        vagrant_dir = os.path.expandvars(vagrant_dir)

        vagrant_env = os.environ.copy()
        v = vagrant.Vagrant(root=vagrant_dir, env=vagrant_env)
        for name, state, provider in (s for s in v.status() if s.state == "running"):
            ssh_config = v.conf(vm_name=name)

            host = ssh_config.get("Host")
            self.inventory.add_host(host)
            self.inventory.set_variable(host, "ansible_user",
                                        ssh_config.get("User", "vagrant"))
            self.inventory.set_variable(host, "ansible_host",
                                        ssh_config["HostName"])
            self.inventory.set_variable(host, "ansible_port",
                                        ssh_config["Port"])
            self.inventory.set_variable(host,
                                        "ansible_private_key_file",
                                        ssh_config["IdentityFile"])

            # Get variables for compose
            self.inventory.hosts[host].address = ssh_config.get(
                "hostname")
            variables = self.inventory.hosts[host].get_vars()

            # Set composed variables
            self._set_composite_vars(
                self.get_option("compose"),
                variables,
                host,
                self.get_option("strict"),
            )

            # Add host to composed groups
            self._add_host_to_composed_groups(
                self.get_option("groups"),
                variables,
                host,
                self.get_option("strict"),
            )

            # Add host to keyed groups
            self._add_host_to_keyed_groups(
                self.get_option("keyed_groups"),
                variables,
                host,
                self.get_option("strict"),
            )
