import { Tabs, Typography } from 'antd'
import DNSHostsTab from './DNSHostsTab'
import DNSCnamesTab from './DNSCnamesTab'

export type DNSTab = 'hosts' | 'cnames'

interface DNSPageProps {
  initialTab?: DNSTab
}

export default function DNSPage({ initialTab = 'hosts' }: DNSPageProps) {
  return (
    <>
      <div className="page-heading">
        <div>
          <Typography.Title level={2}>Local DNS</Typography.Title>
          <Typography.Paragraph type="secondary">Compare and manage custom DNS records across Pi-hole instances.</Typography.Paragraph>
          <Typography.Paragraph type="secondary">Hosts entries can be updated on individual Pi-holes, or at the Hostname level.</Typography.Paragraph>
        </div>
      </div>
      <Tabs defaultActiveKey={initialTab} items={[
        { key: 'hosts', label: 'A/AAAA records', children: <DNSHostsTab /> },
        { key: 'cnames', label: 'CNAME records', children: <DNSCnamesTab /> },
      ]} />
    </>
  )
}
