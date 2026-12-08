<Card size="md" status="榜单暂不可用">
  <Col gap={3}>
    <Row gap={2} align="center">
      <Title value="榜单暂时无法更新" size="md" />
    </Row>
    <Text value="请稍后点击刷新榜单。系统不会用空数据覆盖上一版榜单。" color="secondary" />
    <Button
      label="重新加载"
      style="primary"
      onClickAction={{ type: 'sys.chat', payload: { query: '刷新实时榜单' } }}
    />
  </Col>
</Card>
