StackHPC Ironic environment
~~~~~~~~~~~~~~~~~~~~~~~~~~~

Mixin that adds StackHPC opinionated defaults for Ironic.

Consuming this environment
^^^^^^^^^^^^^^^^^^^^^^^^^^

Add the ``baremetal`` environment to your  ``.kayobe-environment`` file:

.. code-block:: yaml
   :caption: $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/.kayobe-environment

   dependencies:
     - baremetal

Redeploy the loadbalancer, Neutron, Nova, and Ironic:

.. code-block:: console

   kayobe overcloud service deploy -kt loadbalancer,ironic,nova,neutron

Cleaning
^^^^^^^^

Storage
"""""""

Hardware assisted secure erase, i.e the ``erase_devices`` clean step, is
enabled by default. This is normally dependent on the `Hardware Manager
<https://docs.openstack.org/ironic-python-agent/latest/contributor/hardware_managers.html>`__
in use. For example, when using the GenericHardwareManager the priority would
be 10, whereas if using the `ProliantHardwareManager
<https://docs.openstack.org/ironic/latest/admin/drivers/ilo.html#disk-erase-support>`__
it would be 0. The idea is that we will prevent the catastrophic case where
data could be leaked to another tenant; forcing you to have to explicitly relax
this setting if this is a risk you want to take. This can be customised by
editing the following variables:

.. code-block:: yaml
   :caption: $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/kolla/config/ironic.conf

   [deploy]
   erase_devices_priority=10
   erase_devices_metadata_priority=0

See `Ironic documentation
<https://docs.openstack.org/ironic/latest/admin/cleaning.html>`__ for more
details.

Baremetal workflow
^^^^^^^^^^^^^^^^^^

Idempotent playbooks to enroll, inspect and clean baremetal nodes in Ironic.

Inventory
"""""""""

Add nodes to the consuming environment's inventory. All are members of
``baremetal-compute``. Choose the group by role and driver:

* ``baremetal-compute-<driver>``: provided to tenants as Nova instances
* ``baremetal-overcloud-<driver>``: deployed as overcloud hosts (e.g.
  controllers or hypervisors) by ``provision-nova.yml``

where ``<driver>`` is ``redfish`` (preferred) or ``ipmi``. The workflow
playbooks only support Redfish. Use ``redfish`` for Dell nodes too.

Redfish nodes boot using virtual media by default. To use iPXE, set
``ironic_boot_interface: ipxe`` for those nodes, and set
``inspector_enable_discovery: true``, since iPXE inspection needs discovery
DHCP rather than Ironic-managed boot.

.. code-block:: ini
   :caption: $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/inventory/hosts

   [baremetal-compute-redfish]
   gpu-01 redfish_address=10.0.0.11

   [baremetal-overcloud-redfish]
   ctl-01 redfish_address=10.0.0.21

Set ``ironic_resource_class`` and the BMC credentials
(``secrets_redfish_baremetal_username``/``secrets_redfish_baremetal_password``,
``inspector_redfish_username``/``inspector_redfish_password``, or
``ironic_username``/``ironic_password``). Other defaults are in
``inventory/group_vars/baremetal-compute/ironic.yml``, and mirror
https://review.opendev.org/c/openstack/kayobe/+/952979, which Kayobe includes
from 2027.1. For virtual media, the controllers need an address on the OOB network
(``oob_oc_net_name``).

BMC certificate verification is off by default. Set ``ironic_redfish_verify_ca``
to ``true`` or to a CA bundle file to enable it for Ironic and the workflow's
BMC checks.

Enrollment
""""""""""

.. code-block:: console

   kayobe baremetal compute register
   kayobe playbook run $KAYOBE_CONFIG_PATH/environments/baremetal/ansible/baremetal-update.yml

``baremetal-update.yml`` applies the interfaces from group_vars, which Kayobe
2026.1 does not set at registration.

Inspection and cleaning
"""""""""""""""""""""""

.. code-block:: console

   kayobe playbook run $KAYOBE_CONFIG_PATH/environments/baremetal/ansible/baremetal-all.yml

Stages, each skipped once recorded in the node's ``extra`` field:

1. Check BMC is up, move to ``manageable`` and set the resource class to
   ``<ironic_resource_class>_enroll`` (``kayobe_bmc_up``)
2. Redfish inspection (``kayobe_redfish_inspect_done``)
3. Agent inspection, to collect LLDP (``kayobe_agent_inspect_done``)
4. Clean and move to ``available`` (``kayobe_clean_done``)
5. Release for scheduling by setting ``ironic_resource_class``
   (``kayobe_released``)

Until released, nodes keep the ``_enroll`` resource class, to prevent
accidental scheduling of nodes before they're ready. ``baremetal-all.yml``
releases nodes automatically.

Run ``baremetal-clear-prev-inspection.yml`` to repeat inspection and cleaning.
It moves ``available`` and ``clean failed`` nodes back to ``manageable``.

Deploying a hypervisor
""""""""""""""""""""""

Overcloud nodes use the ``flat`` network interface, so networking-generic-switch
does not configure their switch ports. Configure the trunk with the VLANs the
host needs, keeping ``ironic_provision_network`` untagged, either manually or
with ``kayobe physical network configure``.

Add the node to ``baremetal-overcloud-redfish``, then enroll, inspect and
clean it as above. Set the ``ironic_provision_*`` variables (see
``inventory/group_vars/baremetal-overcloud/provision.yml``) and run:

.. code-block:: console

   kayobe playbook run $KAYOBE_CONFIG_PATH/environments/baremetal/ansible/download-host-image.yml
   kayobe playbook run $KAYOBE_CONFIG_PATH/environments/baremetal/ansible/provision-nova.yml --limit <host>

Run ``provision-nova.yml`` with ``-e create_flavor=true`` to create ``ironic_provision_flavor``.

``provision-nova.yml`` pre-creates a Neutron port, named after the host, on
``ironic_provision_network`` and boots the server with it, so the IP survives
server rebuilds. Allocate the host an IP in ``network-allocation.yml`` on
``ironic_provision_net_name`` (default ``admin_oc_net_name``), outside the
Neutron subnet's allocation pool.

Then add the host to the ``compute`` group and run ``kayobe overcloud host
configure`` and ``kayobe overcloud service deploy`` with ``--limit <host>``.

Converting a hypervisor back to a regular baremetal node
""""""""""""""""""""""""""""""""""""""""""""""""""""""""

To convert a hypervisor back to a regular baremetal node, drain and remove it
from the overcloud, then delete the server. Ironic cleans the node and makes it
``available``:

.. code-block:: console

   kayobe playbook run $KAYOBE_CONFIG_PATH/environments/baremetal/ansible/provision-nova.yml --limit <host> -e force_server_delete=true

Remove the trunk configuration from the switch port(s), manually or with
``kayobe physical network configure``. Once the node uses the ``neutron``
network interface, networking-generic-switch moves the port(s) between VLANs
for cleaning, provisioning and tenant networks. Move the node to
``baremetal-compute-redfish`` and apply the tenant resource class and network
interface. Ironic only allows the network interface to
change in maintenance mode:

.. code-block:: console

   openstack baremetal node maintenance set <host>
   kayobe playbook run $KAYOBE_CONFIG_PATH/environments/baremetal/ansible/baremetal-update.yml --limit <host>
   openstack baremetal node maintenance unset <host>
